"""2026 Wave 11B P2 (68 IDs), #181 open_list/9002001 num, & §1 safe fallbacks.

Strictly in-memory (``persist=False``, isolated UID ``__activity_wave11b_p2_test__``):
- #181: 9002001 returns `num="1"->"0"` on 11002; `11101 open_list` mounts `3200001` under `3200000`,
  `9900110` under `990000`, and `7010201`/`8015709` under `9001200`.
- P2 families: 7130201, 3300101, 3300411, 5200101, 4220201, 4300101, 4310601,
  4090767, 6020101, 4097762, 8014302, 4070064, 8013801, 4098467, plus §1 (`4108561`, `8091001`).
- Verifies total non-specialized `remaining_none <= 300`.
"""
from __future__ import annotations

import copy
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


def _info_map(infos: list[dict]) -> dict[str, str]:
    return {str(it.get("key", "")): str(it.get("value", "")) for it in infos if isinstance(it, dict)}


class Official2026Wave11BP2Tests(unittest.TestCase):
    TEST_UID = "__activity_wave11b_p2_test__"

    def setUp(self) -> None:
        self.store: dict[str, dict] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 100
        base["role"]["open_day"] = 7
        self.store[self.TEST_UID] = copy.deepcopy(base)
        self.sess = SimpleNamespace(uid=self.TEST_UID)

        def _fake_load(uid: str) -> dict:
            if uid not in self.store:
                _st = player_state._build_initial_state(uid)
                player_state.ensure_welfare_period_resets(_st)
                self.store[uid] = _st
            return copy.deepcopy(self.store[uid])

        def _fake_save(uid: str, st: dict) -> None:
            self.store[uid] = copy.deepcopy(st)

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
        return _decode_packets(pkts), copy.deepcopy(self.store[self.TEST_UID])

    def _info_11143(self, act_id: int) -> tuple[list[dict], dict[str, str]]:
        d, _ = self._call(mw._handle_11143_activity_info, 11143, {"id": act_id, "main_id": act_id, "params": 0})
        infos = d[31143][0]["infos"]
        return infos, _info_map(infos)

    def _award_11103(self, act_id: int, key: str, value: str) -> tuple[dict, dict, dict]:
        d, st = self._call(
            wh._handle_11103_get_activity_award,
            11103,
            {"id": act_id, "infos": [{"key": key, "value": value}]},
        )
        return d, d[31103][0], st

    def test_01_181_open_list_and_p2_families_part1(self) -> None:
        # #181: 9002001 num & open_list mounts
        self.store[self.TEST_UID]["role"]["open_day"] = 1
        m_92 = self._info_11143(9002001)[1]
        self.assertEqual(m_92, {"state": "1", "num": "1"})
        self._call(mw._handle_11002_charge_item, 11002, {"id": 900200101})
        self.assertEqual(self._info_11143(9002001)[1], {"state": "2", "num": "0"})

        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        groups = {str(grp["key"]): {str(it["key"]) for it in (grp.get("value") or [])} for grp in d_open[31101][0]["open_list"]}
        self.assertIn("3200001", groups.get("3200000", set()))
        self.assertIn("9900110", groups.get("990000", set()))
        self.assertIn("7010201", groups.get("9001200", set()))
        self.assertIn("8015709", groups.get("9001200", set()))

        # 7130201 ActBaiLianView
        _, r_bl1, _ = self._award_11103(7130201, "ten", "1")
        self.assertEqual(r_bl1["success"], 1)
        self.assertEqual(_info_map(r_bl1["infos"])["get_num"], "10")
        p0 = len(self.store[self.TEST_UID].get("partners") or [])
        _, r_bl2, st_bl2 = self._award_11103(7130201, "get", "1")
        self.assertEqual(r_bl2["success"], 1)
        self.assertEqual(len(st_bl2.get("partners") or []) - p0, 10)

        # 3300101 & 3300411 XuKong
        self.assertEqual(self._info_11143(3300101)[1]["state"], "1")
        self.assertEqual(self._award_11103(3300411, "1", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001091, 1))
        _, r_xk, st_xk = self._award_11103(3300411, "1", "1")
        self.assertEqual(r_xk["success"], 1)
        self.assertEqual(_bag_count(st_xk, 203001091), 0)
        self.assertEqual(self._award_11103(3300411, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(3300411, "get", "1")[1]["success"], 0)

        # 5200101 ActStoneWishView: free draw -> broke blocked
        j52_0 = _currency(self.store[self.TEST_UID], 200000003)
        _, r_52, st_52 = self._award_11103(5200101, "state", "1")
        self.assertEqual(r_52["success"], 1)
        self.assertEqual(_currency(st_52, 200000003) - j52_0, 100)
        self.assertEqual(_info_map(r_52["infos"])["free"], "0")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        self.assertEqual(self._award_11103(5200101, "state", "1")[1]["success"], 0)

        # 4220201 ActSaijiXunbaoView: cost 203002164 increments num
        self.assertEqual(self._award_11103(4220201, "get", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002164, 1))
        _, r_sj, st_sj = self._award_11103(4220201, "get", "1")
        self.assertEqual(r_sj["success"], 1)
        self.assertEqual(_bag_count(st_sj, 203002164), 0)
        self.assertEqual(_info_map(r_sj["infos"])["num"], "1")

    def test_02_p2_families_part2_and_coverage_threshold(self) -> None:
        # 4300101 GreekActMiBao & 4310601 MuBiaoTaskView
        self.assertEqual(self._award_11103(4300101, "award", "1")[1]["success"], 0)
        # Seed item_id if required for box 0 and verify score accumulation
        it_box0 = int((wh._resolve_act_cfg_with_skin(4300101)[0]["award_box"]["0"].get("item_id")) or 0)
        if it_box0 > 0:
            player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, it_box0, 1))
        _, r_mb, _ = self._award_11103(4300101, "get", "0_1")
        self.assertEqual(r_mb["success"], 1)
        self.assertEqual(_info_map(r_mb["infos"])["score"], "30")

        self.assertEqual(self._award_11103(4310601, "otherget", "200")[1]["success"], 0)
        _, r_mt, _ = self._award_11103(4310601, "getall", "1")
        self.assertEqual(r_mt["success"], 1)
        self.assertGreater(int(_info_map(r_mt["infos"])["exp"]), 0)

        # 4090767, 6020101, 4097762, 8014302, 4070064, 8013801, 4108561, 8091001
        self.assertEqual(self._info_11143(4090767)[1]["free_num"], "1")
        self.assertEqual(self._info_11143(6020101)[1]["rest"], "1")
        self.assertEqual(self._info_11143(4070064)[1]["state"], "1")
        self.assertIn("awardInfo", self._info_11143(8013801)[1])
        self.assertEqual(self._info_11143(4108561)[1]["state"], "1")
        self.assertEqual(self._info_11143(8091001)[1]["state"], "1")

        self.assertEqual(self._award_11103(4097762, "help", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001080, 1))
        self.assertEqual(self._award_11103(4097762, "help", "1")[1]["success"], 1)

        self.assertEqual(self._award_11103(8014302, "get", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001057, 1))
        _, r_tg, st_tg = self._award_11103(8014302, "get", "1")
        self.assertEqual(r_tg["success"], 1)
        self.assertEqual(_bag_count(st_tg, 203001057), 0)
        self.assertEqual(_info_map(r_tg["infos"])["times"], "1")

        # Full scan remaining_none <= 300
        ac = config_loader.get_table("activityConfig") or {}
        st_scan = copy.deepcopy(self.store[self.TEST_UID])
        none_cnt = 0
        for k, row in ac.items():
            if not str(k).isdigit() or not isinstance(row, dict):
                continue
            v = config_loader.get_activity_variant(row) or {}
            if not v:
                continue
            if wh._build_wave6_activity_infos(st_scan, int(k)) is None:
                infos = wh.build_limited_activity_infos(st_scan, int(k))
                if infos and infos == [{"key": "day", "value": "7"}, {"key": "claimed", "value": ""}]:
                    none_cnt += 1
        self.assertLessEqual(none_cnt, 300)

    def test_03_audit_185_anti_exploit_and_missing_branches(self) -> None:
        # 1) 4220301 & 9000031: reject unbought claim, grant after 11002, block repeat
        self.assertEqual(self._award_11103(4220301, "get", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 422030101})
        self.assertEqual(self._award_11103(4220301, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4220301, "get", "1")[1]["success"], 0)

        self.assertEqual(self._award_11103(9000031, "recruit", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 9000031})
        self.assertEqual(self._award_11103(9000031, "recruit", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(9000031, "recruit", "1")[1]["success"], 0)

        # 2) 8013801: key="nums" must NOT clobber awardInfo="101#0"
        _, r_838, _ = self._award_11103(8013801, "nums", "1")
        self.assertEqual(r_838["success"], 1)
        self.assertEqual(_info_map(r_838["infos"])["awardInfo"], "101#0")

        # 3) 4090767: 1 free draw then reject broke draw
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        self.assertEqual(self._award_11103(4090767, "recruit", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4090767, "recruit", "1")[1]["success"], 0)

        # 4) 8014809: buy requires jade (deducts 30), integral requires integral points
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        self.assertEqual(self._award_11103(8014809, "buy", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(8014809, "integral", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 100
        _, r_809_b, st_809_b = self._award_11103(8014809, "buy", "1")
        self.assertEqual(r_809_b["success"], 1)
        self.assertEqual(_currency(st_809_b, 200000003), 70)

        # 5) 8014905: gift_buy requires prize cost & rejects duplicate
        self.store[self.TEST_UID]["currencies"]["200000002"] = 0
        self.assertEqual(self._award_11103(8014905, "gift_buy", "0")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000002"] = 2000000
        self.assertEqual(self._award_11103(8014905, "gift_buy", "0")[1]["success"], 1)
        self.assertEqual(self._award_11103(8014905, "gift_buy", "0")[1]["success"], 0)

        # 6) 8014662: order requires cost 100 jade, state requires order==2 & rejects duplicate
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        self.assertEqual(self._award_11103(8014662, "order", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(8014662, "state", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 100
        self.assertEqual(self._award_11103(8014662, "order", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8014662, "state", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8014662, "state", "1")[1]["success"], 0)

        # 7) 4310601: role level < 20 gates tab "3" item "1" ("need=20"), level 100 unlocks
        self.store[self.TEST_UID]["role"]["level"] = 10
        self.assertEqual(self._award_11103(4310601, "get", "3_1")[1]["success"], 0)
        self.store[self.TEST_UID]["role"]["level"] = 100
        self.assertEqual(self._award_11103(4310601, "get", "3_1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4310601, "get", "3_1")[1]["success"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
