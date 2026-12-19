"""2026 Wave 11A dedicated activity, longtermplan, and lifetime card protocol tests.

Strictly in-memory (``persist=False``, isolated UID ``__activity_wave11a_test__``):
- 4210201 (ChaoZhiFundSecView single state) vs 4210202 (XilaFundWindow isRecharge/day/state + bulk get)
- 8015709 (ActMeiShanTrailView: first/pass/get/one_key)
- 9002299, 9010256, 8013601/8013701, 6010101/4310701/9022301, 7010201
- 8014704 (send/pro/mask/big material contribution)
- 9000055 (NewRechargeCZWindow), 9931001/9931004 (longtermplan 252 tasks + getall/otherget)
- 4018393 (ActYuanxiaoCardView), 9900110/9900199/9900299 (ZhongShengCardView + head frame + daily mail)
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


class Official2026Wave11ATests(unittest.TestCase):
    TEST_UID = "__activity_wave11a_test__"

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

    def test_01_4210201_vs_4210202_and_8015709_meishan(self) -> None:
        # 4210201 ChaoZhiFundSecView: single-value state "0" -> "1" -> "2"
        _, m_201 = self._info_11143(4210201)
        self.assertEqual(m_201["state"], "0")
        self.assertIn("#", m_201["date"])
        self.assertEqual(self._award_11103(4210201, "get", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 421020100})
        self.assertEqual(self._info_11143(4210201)[1]["state"], "1")
        _, r_201, _ = self._award_11103(4210201, "get", "1")
        self.assertEqual(r_201["success"], 1)
        self.assertEqual(_info_map(r_201["infos"])["state"], "2")
        self.assertEqual(self._award_11103(4210201, "get", "1")[1]["success"], 0)

        # 4210202 XilaFundWindow: isRecharge + day + multi-day state + bulk get:""
        _, m_202 = self._info_11143(4210202)
        self.assertEqual(m_202["isRecharge"], "0")
        self.assertEqual(self._award_11103(4210202, "get", "")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 421020200})
        self.assertEqual(self._info_11143(4210202)[1]["isRecharge"], "1")
        _, r_202, _ = self._award_11103(4210202, "get", "")
        self.assertEqual(r_202["success"], 1)
        self.assertTrue(_info_map(r_202["infos"])["state"].startswith("1#2_"))
        self.assertEqual(self._award_11103(4210202, "get", "")[1]["success"], 0)

        # 8015709 ActMeiShanTrailView: first -> pass("1") -> one_key("1") -> dup block
        _, m_ms = self._info_11143(8015709)
        self.assertEqual(m_ms["is_first"], "0")
        self.assertEqual(self._award_11103(8015709, "first", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8015709, "pass", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8015709, "pass", "1")[1]["success"], 0)
        _, r_ms_ok, _ = self._award_11103(8015709, "one_key", "1")
        self.assertEqual(r_ms_ok["success"], 1)
        m_ms_after = _info_map(r_ms_ok["infos"])
        self.assertEqual(m_ms_after["is_first"], "1")
        self.assertEqual(m_ms_after["pass"], "1")
        self.assertTrue(m_ms_after["gift_state"].startswith("1#2#0"))
        self.assertEqual(self._award_11103(8015709, "one_key", "1")[1]["success"], 0)

    def test_02_wave11a_entries_material_longtermplan_and_lifetime_cards(self) -> None:
        # 9002299 & 9010256 entries + initial 9900110 inactive state & isPayM=0
        self.assertIn("9002201", self._info_11143(9002299)[1])
        self.assertEqual(self._info_11143(9010256)[1]["state"], "1#1_2#1_3#1")
        self.assertEqual(self._info_11143(9900110)[1], {"state": "0", "isPayM": "0"})

        # 8013601 ActCountView & 8013701
        self.assertEqual(self._info_11143(8013701)[1]["state"], "1")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 30000
        b48_0 = _bag_count(self.store[self.TEST_UID], 202001048)
        _, r_ct, st_ct = self._award_11103(8013601, "get", "1")
        self.assertEqual(r_ct["success"], 1)
        self.assertEqual(_currency(st_ct, 200000003), 0)
        self.assertEqual(_bag_count(st_ct, 202001048) - b48_0, 1)
        self.assertEqual(self._award_11103(8013601, "get", "1")[1]["success"], 0)

        # 6010101 NewYearTouziView (+ 4310701 / 9022301) & 7010201 ShanHaiOrderWindow
        self.assertIn("_", self._info_11143(4310701)[1]["state"])
        self.assertIn("_", self._info_11143(9022301)[1]["state"])
        self.assertEqual(self._award_11103(6010101, "get", "1")[1]["success"], 0)
        self.store[self.TEST_UID].setdefault("welfare", {})["total_recharge_rmb"] = 500
        j60_0 = _currency(self.store[self.TEST_UID], 200000003)
        _, r_tz, st_tz = self._award_11103(6010101, "get", "1")
        self.assertEqual(r_tz["success"], 1)
        self.assertGreater(_currency(st_tz, 200000003), j60_0)
        self.assertEqual(self._award_11103(6010101, "get", "1")[1]["success"], 0)
        m_701 = self._info_11143(7010201)[1]
        self.assertIn("list_1", m_701)
        self.assertIn("list_2", m_701)

        # 8014704 AnniversaryWindow (#174: percentage `pro` + single-char `pro_award`) & 8014709 ActMiaoBiDQView (`_`-joined `pro_award`, `cur_lv` advances only after `lk in pro_c`)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002072, 25))
        _, r_mat_s, st_mat_s = self._award_11103(8014704, "send", "203002072#25")
        self.assertEqual(r_mat_s["success"], 1)
        self.assertEqual(_bag_count(st_mat_s, 203002072), 0)
        self.assertEqual(_info_map(r_mat_s["infos"])["pro"], "0")
        self.assertEqual(_info_map(r_mat_s["infos"])["pro_award"], "0")
        self.assertEqual(_info_map(r_mat_s["infos"])["make"], "25")
        self.assertEqual(self._award_11103(8014704, "mask", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8014704, "mask", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(8014704, "pro", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["tasks"]["wave6"]["8014704"]["pro"] = 14000000
        self.assertEqual(_info_map(self._info_11143(8014704)[0])["pro"], "100")
        self.assertEqual(_info_map(self._info_11143(8014704)[0])["pro_award"], "1")
        _, r_pro_ok, _ = self._award_11103(8014704, "pro", "1")
        self.assertEqual(r_pro_ok["success"], 1)
        self.assertEqual(_info_map(r_pro_ok["infos"])["level"], "2")
        self.assertEqual(self._award_11103(8014704, "pro", "1")[1]["success"], 0)

        # 8014709 keeps raw pro & "_" pro_award, and holds level=="1" until pro "1" claimed
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("wave6", {})["8014709"] = {"pro": 45000000}
        m_709 = self._info_11143(8014709)[1]
        self.assertEqual(m_709["level"], "1")
        self.assertEqual(m_709["pro"], "45000000")
        self.assertEqual(m_709["pro_award"], "1_0_0")
        _, r_709, _ = self._award_11103(8014709, "pro", "1")
        self.assertEqual(r_709["success"], 1)
        self.assertEqual(_info_map(r_709["infos"])["level"], "2")
        self.assertEqual(_info_map(r_709["infos"])["pro_award"], "2_0_0")

        # 9000055 NewRechargeCZWindow: blocked before 11002(900001105), grants day 1 after buy
        self.assertEqual(self._award_11103(9000055, "get", "1_1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 900001105})
        b417_0 = _bag_count(self.store[self.TEST_UID], 205041705)
        _, r_55, st_55 = self._award_11103(9000055, "get", "1_1")
        self.assertEqual(r_55["success"], 1)
        self.assertEqual(_bag_count(st_55, 205041705) - b417_0, 50)
        self.assertEqual(self._award_11103(9000055, "get", "1_1")[1]["success"], 0)

        # 9931001 & 9931004 longtermplan (252 tasks): getall raises nums
        _, m_lt0 = self._info_11143(9931001)
        self.assertIn("ohters", m_lt0)
        self.assertEqual(m_lt0["nums"], "0")
        _, r_lt_all, _ = self._award_11103(9931001, "getall", "1")
        self.assertEqual(r_lt_all["success"], 1)
        self.assertGreater(int(_info_map(r_lt_all["infos"])["nums"]), 0)
        self.assertIn("ohters", self._info_11143(9931004)[1])

        # 4018393 ActYuanxiaoCardView
        b04_0 = _bag_count(self.store[self.TEST_UID], 203000004)
        _, r_yx_f, st_yx_f = self._award_11103(4018393, "free", "1")
        self.assertEqual(r_yx_f["success"], 1)
        self.assertEqual(_bag_count(st_yx_f, 203000004) - b04_0, 1)
        self.assertEqual(self._award_11103(4018393, "free", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4018393, "state", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 4018393})
        self.assertEqual(self._info_11143(4018393)[1]["buy"], "1")
        self.assertEqual(self._award_11103(4018393, "state", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4018393, "state", "1")[1]["success"], 0)

        # 9900110 (11002 activation -> lifetime_cards, head_frames 60100014, daily mail, 2nd buy blocked; never push 60100014 into 50006!)
        self.assertEqual(self._info_11143(9900110)[1]["state"], "0")
        d_lt, st_lt = self._call(mw._handle_11002_charge_item, 11002, {"id": 9900110})
        self.assertIn(50006, d_lt)
        cids_50006 = {str(p["key"]) for p in d_lt[50006][0]["cid_list"]}
        self.assertIn("201900014", cids_50006)
        self.assertNotIn("60100014", cids_50006)
        self.assertEqual(_bag_count(st_lt, 60100014), 0)
        self.assertIn(60100014, st_lt.get("head_frames") or [])
        self.assertTrue(any(str(m.get("id", "")).startswith("lifetime_9900110_") for m in (st_lt.get("mails") or [])))
        self.assertEqual(self._info_11143(9900110)[1]["state"], "1")
        self.assertNotIn(50006, self._call(mw._handle_11002_charge_item, 11002, {"id": 9900110})[0])

        # 9900199 & 9900299 (11103 state="1" activation + dup block + isPayM=1 after super month)
        for aid_lt in (9900199, 9900299):
            self.assertEqual(self._info_11143(aid_lt)[1]["state"], "0")
            _, r_act, st_act = self._award_11103(aid_lt, "state", "1")
            self.assertEqual(r_act["success"], 1)
            self.assertEqual(_info_map(r_act["infos"])["state"], "1")
            self.assertEqual(_bag_count(st_act, 201900014), 2 if aid_lt == 9900199 else 3)
            self.assertEqual(self._award_11103(aid_lt, "state", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 199})
        self.assertEqual(self._info_11143(9900199)[1]["isPayM"], "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
