"""2026 Wave 10 Batch 2 (8 high-reuse families) & #139 guard protocol tests.

Strictly in-memory (``persist=False``, isolated UID ``__activity_wave10_batch2_test__``):
1. YunYouChild sibling (9003402)
2. XianMo CiFu (3003501: target / nums / state)
3. DropBox (4104801: state="1")
4. TianJiGeCFView (3200001: item / free_time / lucky / recruit)
5. Cross-server Festival Boss (4012302 + 11115 timer)
6. CSGO QiXi Wish (4014588: infos[0]="times", infos[1]="award", half-price jade)
7. XianYu Pool (4016189: awardPool / records)
8. New Shenmo/Elite Recruit (4013591: list mustbe_number & recruit)
Plus #139 guards (8015709 excluded from single-pack, 4023606 locks item after flop).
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


class Official2026Wave10Batch2Tests(unittest.TestCase):
    TEST_UID = "__activity_wave10_batch2_test__"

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

    def test_01_batch2_families_1_to_4(self) -> None:
        # 1) YunYouChild sibling (9003402)
        _, m_yy = self._info_11143(9003402)
        self.assertTrue(m_yy["state"].startswith("0#1_1#1"))
        self.assertEqual(self._award_11103(9003402, "get", "0")[1]["success"], 1)
        self.assertEqual(self._award_11103(9003402, "get", "0")[1]["success"], 0)

        # 2) XianMo CiFu (3003501): task=110 draws < 50 fails, >= 50 unlocks target & nums
        _, m_xm = self._info_11143(3003501)
        self.assertIn("#0#0", m_xm["target"])
        self.assertEqual(self._award_11103(3003501, "target", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(3003501, "nums", "1")[1]["success"], 0)

        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("wave6", {}).setdefault("3003101", {})["draws"] = 50
        b09_0 = _bag_count(self.store[self.TEST_UID], 203001009)
        _, r_xm_t, st_xm_t = self._award_11103(3003501, "target", "1")
        self.assertEqual(r_xm_t["success"], 1)
        self.assertEqual(_bag_count(st_xm_t, 203001009) - b09_0, 10)
        self.assertEqual(self._award_11103(3003501, "target", "1")[1]["success"], 0)

        _, r_xm_n, st_xm_n = self._award_11103(3003501, "nums", "1")
        self.assertEqual(r_xm_n["success"], 1)
        self.assertEqual(_bag_count(st_xm_n, 203001009) - b09_0, 20)
        self.assertEqual(_info_map(r_xm_n["infos"])["nums"], "50#10")
        self.assertEqual(self._award_11103(3003501, "nums", "1")[1]["success"], 0)

        # 3) Drop Box (4104801)
        _, m_db = self._info_11143(4104801)
        self.assertEqual(m_db["state"], "1")

        # 4) TianJiGeCFView (3200001): select item -> free_time draw -> 5-pull -> lucky summon
        _, m_tj = self._info_11143(3200001)
        self.assertEqual(m_tj["free_time"], "0")
        self.assertEqual(self._award_11103(3200001, "1", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(3200001, "item", "201000103")[1]["success"], 1)
        _, r_tj1, _ = self._award_11103(3200001, "1", "1")
        self.assertEqual(r_tj1["success"], 1)
        m_tj1 = _info_map(r_tj1["infos"])
        self.assertEqual(m_tj1["free_time"], "0")
        self.assertIn("recruit", m_tj1)
        # 2nd free draw exhausts free_time=2 -> "43200", 3rd blocked with zero cost/jade
        _, r_tj2, _ = self._award_11103(3200001, "1", "1")
        self.assertEqual(r_tj2["success"], 1)
        m_tj2 = _info_map(r_tj2["infos"])
        self.assertEqual(m_tj2["free_time"], "43200")
        self.assertGreater(int(m_tj2["lucky"]), 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        self.assertEqual(self._award_11103(3200001, "1", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 1000
        _, r_tj3, st_tj3 = self._award_11103(3200001, "1", "1")
        self.assertEqual(r_tj3["success"], 1)
        self.assertLess(_currency(st_tj3, 200000003), 1000)

        # Seed 1000+ lucky to verify lucky summon deduction & grant
        self.store[self.TEST_UID]["tasks"]["wave6"]["3200001"]["lucky"] = 1000
        _, r_tjl, _ = self._award_11103(3200001, "lucky", "1")
        self.assertEqual(r_tjl["success"], 1)
        m_tjl = _info_map(r_tjl["infos"])
        self.assertEqual(m_tjl["big_count"], "1")
        self.assertIn("201000103_1", m_tjl["recruit"])

    def test_02_batch2_families_5_to_8_and_139_guards(self) -> None:
        # 5) Cross-server Festival Boss (4012302 + 11115)
        self.assertEqual(self._info_11143(4012302)[1]["state"], "1")
        d_1115, _ = self._call(wh._handle_11115_jieriboss_send, 11115, {"act_id": 4012302})
        self.assertIn(31115, d_1115)
        self.assertTrue(bool(d_1115[31115][0].get("timer")))

        # 6) CSGO QiXi Wish (4014588): strict [times, award] positional infos + half-price 1st jade draw
        raw_qx0, m_qx0 = self._info_11143(4014588)
        self.assertEqual(raw_qx0[0]["key"], "times")
        self.assertEqual(m_qx0["times"], "10")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 1000
        _, r_qx1, st_qx1 = self._award_11103(4014588, "recruit", "1")
        self.assertEqual(r_qx1["success"], 1)
        self.assertEqual(_currency(st_qx1, 200000003), 250)
        self.assertEqual(r_qx1["infos"][0]["key"], "times")
        self.assertEqual(r_qx1["infos"][0]["value"], "9")
        self.assertEqual(r_qx1["infos"][1]["key"], "award")
        self.assertIn("_", r_qx1["infos"][1]["value"])

        # 7) XianYu Pool (4016189)
        _, m_xy = self._info_11143(4016189)
        self.assertEqual(m_xy["awardPool"], "15000")
        self.assertIn("records", m_xy)

        # 8) New Shenmo/Elite Recruit (4013591): list mustbe_number -> upNum=70, draw works
        _, m_sm = self._info_11143(4013591)
        self.assertEqual(m_sm["upNum"], "70")
        self.assertEqual(self._award_11103(4013591, "item", "12051905")[1]["success"], 1)
        _, r_sm, _ = self._award_11103(4013591, "recruit", "1")
        self.assertEqual(r_sm["success"], 1)
        m_sm_after = _info_map(r_sm["infos"])
        self.assertEqual(m_sm_after["upNum"], "69")
        self.assertIn("recruit", m_sm_after)

        # #139 Guards:
        # (a) 8015709 must return None from _build_wave10_single_pack_infos
        ac = config_loader.get_table("activityConfig") or {}
        rc_cfg = config_loader.get_table("rechargeConfig") or {}
        v_8015709 = config_loader.get_activity_variant(ac.get("8015709") or {}) or {}
        self.assertIsNone(wh._build_wave10_single_pack_infos(8015709, v_8015709, {}, rc_cfg))

        # (b) 4023606 must reject re-selecting `item` after cards have already been flipped (times > 0)
        self.assertEqual(self._award_11103(4023606, "item", "1_1")[1]["success"], 1)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002003, 1))
        self.assertEqual(self._award_11103(4023606, "flop", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4023606, "item", "2_1")[1]["success"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
