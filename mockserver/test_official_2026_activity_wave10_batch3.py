"""2026 Wave 10 Batch 3 (clusters 1~6) & 9001000 rank_type=59 3-col params tests.

Strictly in-memory (``persist=False``, isolated UID ``__activity_wave10_batch3_test__``):
- 9001000 `11701(type=59)`: `<server_id>_<amount>_<power>` 3-segment `params`
- Cluster 1 (relaxed Wave 9 templates): 4017804, 4013611, 4017905/4019058, 3100301, 4105129
- Cluster 2 (UP Hero display): 9012101
- Cluster 3 (Lucky Blind Box): 4016590 (state/award/chargeItem/num + open/refresh/getAll)
- Cluster 4 (Red Rain): 4012202 (open/count/timer/num + daily_limit=3)
- Cluster 5 (Beast Subdue): 4020508 (`type/pro/num` + `10006` reduces `num` & `pro`)
- Cluster 6 (small high-value clusters): 4013211, 8015306, 4080101, 7170001, 4210202, 9002001, 9000256
- Full `activityConfig` scan asserting unspecialized `None` rows <= 460.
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
from handlers import task_rank_handlers as tr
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


class Official2026Wave10Batch3Tests(unittest.TestCase):
    TEST_UID = "__activity_wave10_batch3_test__"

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

    def test_01_rank59_and_batch3_clusters_1_to_3(self) -> None:
        # #143: 9001000 rank_type=59 must return <server_id>_<amount>_<power> (3 parts)
        self.store[self.TEST_UID].setdefault("welfare", {})["total_recharge_rmb"] = 328
        d_rk, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": 59, "same_id": 0, "force": 0})
        rk = d_rk[31701][0]
        self.assertEqual(len(rk["my_rank"]["params"].split("_")), 3)
        self.assertEqual(rk["my_rank"]["params"].split("_")[1], "328")
        self.assertTrue(all(len(ent["params"].split("_")) == 3 for ent in rk["rank_list"]))

        # Cluster 1: relaxed Wave 9 families
        self.assertIn("up_time", self._info_11143(4017804)[1])
        self.assertEqual(len(self._info_11143(4013611)[1]["state"].split("_")), 35)
        self.assertIn("score", self._info_11143(4017905)[1])
        self.assertIn("score", self._info_11143(4019058)[1])
        self.assertIn("pity", self._info_11143(3100301)[1])
        self.assertEqual(self._info_11143(4105129)[1]["free"], "1")
        # #149 item 2: 4105129 `state` round switch falls back to 4105172_round cleanly ("1" -> "2")
        _, r_129_st, _ = self._award_11103(4105129, "state", "1")
        self.assertEqual(r_129_st["success"], 1)
        self.assertEqual(_info_map(r_129_st["infos"])["type"], "2")

        # Cluster 2: UP Hero Pool display
        self.assertEqual(self._info_11143(9012101)[1]["state"], "1")

        # Cluster 3: Lucky Blind Box (4016590)
        _, m_bb = self._info_11143(4016590)
        self.assertEqual(m_bb["num"], "12")
        self.assertEqual(self._award_11103(4016590, "open", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001073, 12))
        _, r_bb_1, st_bb_1 = self._award_11103(4016590, "open", "1")
        self.assertEqual(r_bb_1["success"], 1)
        self.assertEqual(_bag_count(st_bb_1, 203001073), 11)
        self.assertEqual(self._award_11103(4016590, "open", "1")[1]["success"], 0)

        _, r_bb_all, st_bb_all = self._award_11103(4016590, "getAll", "1")
        self.assertEqual(r_bb_all["success"], 1)
        self.assertEqual(_bag_count(st_bb_all, 203001073), 0)
        _, r_bb_ref, _ = self._award_11103(4016590, "refresh", "1")
        self.assertEqual(r_bb_ref["success"], 1)
        self.assertEqual(_info_map(r_bb_ref["infos"])["num"], "11")

    def test_02_batch3_clusters_4_to_6_and_coverage_threshold(self) -> None:
        # Cluster 4: Red Rain (4012202): open=1, daily_limit=3
        _, m_rr = self._info_11143(4012202)
        self.assertEqual(m_rr["open"], "1")
        self.assertEqual(m_rr["count"], "3")
        for step in range(1, 4):
            _, r_rr, _ = self._award_11103(4012202, "get", "1")
            self.assertEqual(r_rr["success"], 1)
            self.assertEqual(_info_map(r_rr["infos"])["count"], str(3 - step))
            self.assertEqual(_info_map(r_rr["infos"])["num"], str(step))
        self.assertEqual(self._award_11103(4012202, "get", "1")[1]["success"], 0)

        # Cluster 5: Beast Subdue (4020508 + 10006) & #149 non-overflow award check (no 200M item bug)
        _, m_bs0 = self._info_11143(4020508)
        self.assertEqual(m_bs0["pro"], "100")
        n0 = int(m_bs0["num"])
        it_bs0 = _bag_count(self.store[self.TEST_UID], 203002208)
        j_bs0 = _currency(self.store[self.TEST_UID], 200000003)
        d_bs1, st_bs1 = self._call(wh._handle_10006_act_fight, 10006, {"act_id": "4020508", "fight_type": 401})
        self.assertIn(50001, d_bs1)
        self.assertIn(31102, d_bs1)
        d_it_bs = _bag_count(st_bs1, 203002208) - it_bs0
        d_j_bs = _currency(st_bs1, 200000003) - j_bs0
        self.assertLessEqual(d_it_bs, 1)
        self.assertLessEqual(d_j_bs, 100)
        self.assertGreaterEqual(d_it_bs + d_j_bs, 1)
        m_bs1 = _info_map(d_bs1[31102][0]["infos"])
        self.assertEqual(int(m_bs1["num"]), n0 - 1)
        self.assertLess(int(m_bs1["pro"]), 100)

        # #150/#152: 11101 open_list mounts 3005001/3005101/9001640 & Wave 10 samples into existing main_ids
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        open_all = {str(it["key"]) for grp in d_open[31101][0]["open_list"] for it in (grp.get("value") or [])}
        for wid in ("3005001", "3005101", "9001640", "3200001", "4013591", "4014588", "4016590", "4020508", "4080101", "4102653", "4210202"):
            self.assertIn(wid, open_all)

        # Cluster 6.1: StarGrowth sibling (4013211)
        _, r_sg, _ = self._award_11103(4013211, "get_free", "1")
        self.assertEqual(r_sg["success"], 1)
        self.assertEqual(self._award_11103(4013211, "get_free", "1")[1]["success"], 0)

        # Cluster 6.2: Two-layer recharge_grade coin exchange (8015306 slot "0" free cost=0)
        j80_0 = _currency(self.store[self.TEST_UID], 200000003)
        _, r_st, st_st = self._award_11103(8015306, "get", "0")
        self.assertEqual(r_st["success"], 1)
        self.assertEqual(_currency(st_st, 200000003) - j80_0, 50)
        self.assertEqual(self._award_11103(8015306, "get", "0")[1]["success"], 0)

        # Cluster 6.3: 4080101 / 7170001 / 4210202 sign_day
        self.assertEqual(self._award_11103(4080101, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4080101, "get", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(7170001, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(7170001, "get", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4210202, "get", "")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 421020200})
        m_422 = self._info_11143(4210202)[1]
        self.assertEqual(m_422["isRecharge"], "1")
        self.assertIn("day", m_422)
        self.assertEqual(self._award_11103(4210202, "get", "")[1]["success"], 1)
        self.assertEqual(self._award_11103(4210202, "get", "")[1]["success"], 0)

        # Cluster 6.4 & 6.5: 9002001 & 9000256
        self.assertEqual(self._info_11143(9002001)[1]["state"], "1")
        self.assertEqual(self._info_11143(9000256)[1]["state"], "1#1_2#1_3#1")

        # Verify total specialized coverage across 3,134+ non-placeholder rows keeps remaining_none <= 460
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
                # Only count items not handled by legacy/dedicated pre-_build_wave6 builders
                infos = wh.build_limited_activity_infos(st_scan, int(k))
                if infos and infos == [{"key": "day", "value": "7"}, {"key": "claimed", "value": ""}]:
                    none_cnt += 1
        self.assertLessEqual(none_cnt, 460)


if __name__ == "__main__":
    unittest.main(verbosity=2)
