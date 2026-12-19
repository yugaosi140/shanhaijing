"""2026 Wave 8 standalone popups & heavy interaction end-to-end protocol tests.

Covers:
- 11136~11142 ZhuChuang (BrawlConfig / ZhuchuangPKView)
- 21701~21711 KaoGu (Act4500200Config / KaoGuWindow)
- 10292 / 30292 ReturnSelf (ReturnSelfConfig / PartnerUpStarGuizhenView)
- 11108 / 11109 QuanMinFuli (group_buy)
- 11114 / 11133~11135 WenJuan
- 11145 / 11149 Manghe & UpStar push gift (9800101 recharge)

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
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
from handlers import late_systems_handlers as ls
from handlers import mail_welfare_handlers as mw
from handlers import partner_handlers as ph
from handlers import recruit_handlers as rh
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


class Official2026Wave8Tests(unittest.TestCase):
    TEST_UID = "__activity_wave8_test__"

    def setUp(self) -> None:
        self.store: dict[str, dict] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 80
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

    def test_01_11136_to_11142_zhuchuang_full_loop(self) -> None:
        d_info, _ = self._call(rh._handle_11136_zhuchuang_info, 11136, {"act_id": 4240101, "main_id": 4240000})
        tinfo_31136 = d_info[31136][0]["team_info"]
        self.assertEqual(len(tinfo_31136), 8)
        self.assertTrue(all(it["key"] in {"85", "86", "87", "88", "89", "90", "91", "92"} and len(it["value"].split("_")) == 3 for it in tinfo_31136))
        d_match, _ = self._call(rh._handle_11137_zhuchuang_match, 11137, {"act_id": 4240101, "main_id": 4240000})
        self.assertGreater(len(d_match[31137][0]["match"]["tensa"]), 0)
        d_pk, _ = self._call(rh._handle_11138_zhuchuang_pk, 11138, {"act_id": 4240101, "main_id": 4240000})
        self.assertTrue(all(len(s.split("#")) == 5 for s in d_pk[31138][0]["team_info"].split("_")))
        self.assertEqual(d_pk[31138][0]["vs_id"], "")

        # Unvoted award claim blocked, zero-jade vote blocked
        self.assertEqual(self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4240101})[0], {})
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        _, st_broke = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"main_id": 4240000, "act_id": 4240101, "team_id": "2", "cost_id": 200000003})
        self.assertNotIn("voted_team", st_broke["welfare"].get("zhuchuang") or {})

        # Valid vote deducts 1 jade, sets voted_team="86" and vs_id="85_86", blocks 2nd vote
        self.store[self.TEST_UID]["currencies"]["200000003"] = 50
        d_v1, st_v1 = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"main_id": 4240000, "act_id": 4240101, "team_id": "2", "cost_id": 200000003})
        self.assertEqual(_currency(st_v1, 200000003), 49)
        self.assertEqual(st_v1["welfare"]["zhuchuang"]["voted_team"], "86")
        self.assertIn(50002, d_v1)
        self.assertTrue(all(len(s.split("#")) == 5 for s in d_v1[31139][0]["team_info"].split("_")))
        d_pk2, _ = self._call(rh._handle_11138_zhuchuang_pk, 11138, {"act_id": 4240101, "main_id": 4240000})
        self.assertEqual(d_pk2[31138][0]["vs_id"], "85_86")
        d_v2, st_v2 = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"main_id": 4240000, "act_id": 4240101, "team_id": "1", "cost_id": 200000003})
        self.assertEqual(_currency(st_v2, 200000003), 49)
        self.assertNotIn(50002, d_v2)

        d_msg, _ = self._call(rh._handle_11140_zhuchuang_send, 11140, {"msg": "Wave8应援"})
        self.assertEqual(d_msg[31140][0]["success"], 1)
        d_zan, _ = self._call(rh._handle_11141_zhuchuang_zan, 11141, {"info": "c_1"})
        self.assertEqual(d_zan[31141][0]["info"], "c_1")

        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_aw, st_aw = self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4240101})
        self.assertIn(50006, d_aw)
        self.assertEqual(_currency(st_aw, 200000003) - j0, 300)
        self.assertEqual(self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4240101})[0], {})
        # #130 guard: cross-act_id replay (4070064) must also be rejected once award_claimed is True
        self.assertEqual(self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4070064})[0], {})

    def test_02_21701_to_21711_kaogu_and_10292_guizhen_full_loop(self) -> None:
        # KaoGu 21701~21711
        self.assertIn(41701, self._call(ls._handle_21701_kaogu_area_info, 21701, {"msg": 1, "act_id": 4500702})[0])
        self.assertIn(41702, self._call(ls._handle_21702_kaogu_match_info, 21702, {"act_id": 4500702, "area": 1})[0])
        self.assertIn(41704, self._call(ls._handle_21704_kaogu_enter, 21704, {"act_id": 4500702, "area": 1, "match": 1})[0])
        self.assertNotIn(41705, self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 0})[0])

        player_state.mutate_player(self.TEST_UID, lambda st: (player_state.add_item(st, 203002331, 1), player_state.add_item(st, 203002307, 1)))
        d_dig, st_dig = self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 203002331})
        self.assertEqual(_bag_count(st_dig, 203002331), 0)
        self.assertEqual(d_dig[41703][0]["fatigue"], 90)
        self.assertGreaterEqual(d_dig[41703][0]["level"], 2)
        self.assertIn(41705, d_dig)
        self.assertGreaterEqual(len(self._call(ls._handle_21706_kaogu_bag, 21706, {"act_id": 4500702})[0][41706][0]["infos"]), 2)

        d_r1, _ = self._call(ls._handle_21707_kaogu_recover, 21707, {"type": 1})
        self.assertEqual(d_r1[50022][0]["success"], 1)
        self.assertEqual(d_r1[41703][0]["use_fatigue_cnt"], 2)
        d_r2, st_r2 = self._call(ls._handle_21707_kaogu_recover, 21707, {"type": 2})
        self.assertEqual(d_r2[50022][0]["success"], 1)
        self.assertEqual(_bag_count(st_r2, 203002307), 0)

        self.assertIn(41704, self._call(ls._handle_21708_kaogu_occupy, 21708, {"act_id": 4500702, "area": 1, "match": 2})[0])
        self.assertIn(50001, self._call(ls._handle_21710_kaogu_challenge, 21710, {"act_id": 4500702, "area": 1, "match": 2, "pos": 1})[0])
        self.assertIn(41703, self._call(ls._handle_21711_kaogu_match_list, 21711, {"act_id": 4500702, "area": 1})[0])

        # GuiZhen 10292/30292
        pc = config_loader.get_table("partnerConfig") or {}
        q17_cid = next(int(k) for k, v in pc.items() if isinstance(v, dict) and int(v.get("qualification") or 0) == 17)
        q16_cid = next(int(k) for k, v in pc.items() if isinstance(v, dict) and int(v.get("qualification") or 0) == 16)
        self.store[self.TEST_UID]["partners"] = [
            {"uid": "p_w8_main", "cid": q17_cid, "level": 1, "star": 0, "is_team": 1, "is_lock": 0, "power": 1000, "props": []},
            {"uid": "p_w8_f1", "cid": q16_cid, "level": 1, "star": 0, "is_team": 0, "is_lock": 0, "power": 500, "props": []},
        ]
        shard_cid = int(f"2050{str(q17_cid)[3:6]}05")
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, shard_cid, 10))
        d_gz0, _ = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 0, "partner": "p_w8_main", "cost_partner": ""})
        self.assertEqual(d_gz0[30292][0]["add_exp"], 0)
        d_gz1, st_gz1 = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 1, "partner": "p_w8_main", "cost_partner": ""})
        self.assertGreater(d_gz1[30292][0]["add_exp"], 0)
        self.assertEqual(_bag_count(st_gz1, shard_cid), 0)
        d_gz2, _ = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 2, "partner": "p_w8_main", "cost_partner": "p_w8_f1"})
        self.assertEqual(d_gz2[30292][0]["add_exp"], 25)

    def test_03_quanmin_11108_11109_wenjuan_11133_to_11135_and_push_11145_11149(self) -> None:
        # 11108/11109
        self.store[self.TEST_UID]["welfare"].setdefault("charge_bought", {})["w8_seed"] = 4
        b0 = _bag_count(self.store[self.TEST_UID], 203002162)
        d_qm, st_qm = self._call(wh._handle_11109_quanmin_award, 11109, {"type": 4220101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_qm[31109][0]["success"], 1)
        self.assertEqual(_bag_count(st_qm, 203002162) - b0, 250)
        self.assertEqual(self._call(wh._handle_11109_quanmin_award, 11109, {"type": 4220101, "infos": [{"key": "get", "value": "1"}]})[0][31109][0]["success"], 0)

        # 11133 / 11114 / 11134 / 11135
        self.assertEqual(self._call(wh._handle_11133_wenjuan_info, 11133, {})[0][31133][0]["success"], 1)
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_wj, st_wj = self._call(mw._handle_11114_wenjuan_send, 11114, {"main_id": 10, "act_id": 808, "cons": [{"p_id": "1", "answers": [{"key": "1", "value": "A"}]}]})
        self.assertIn(50006, d_wj)
        self.assertIn("808", st_wj["welfare"].get("wenjuan_ready") or [])
        self.assertEqual(_currency(st_wj, 200000003) - j0, 100)
        self.assertEqual(self._call(mw._handle_11134_wenjuan_detail, 11134, {"wj_id": "808"})[0][31134][0]["award"], 2)
        d_wj_dup, st_wj2 = self._call(mw._handle_11135_wenjuan_award, 11135, {"wj_id": "808"})
        self.assertEqual(d_wj_dup[31135][0]["state"], 2)
        self.assertEqual(_currency(st_wj2, 200000003), _currency(st_wj, 200000003))

        # 11145 manghe + 11149 upstar push + 9800101 push pack buy
        d_mh, st_mh = self._call(mw._handle_11145_manghe_post, 11145, {"code": 88, "address": "B", "user_name": "W", "tel": "123"})
        self.assertEqual(d_mh[31145][0]["state"], "1#0")
        self.assertEqual(d_mh[31145][0]["item"], 200000002)
        self.assertEqual(_currency(st_mh, 200000003) - _currency(st_wj2, 200000003), 100)

        self.store[self.TEST_UID].setdefault("tasks", {})["upstar_act_id"] = 9800101
        d_up, _ = self._call(wh._handle_11149_act_upstar_push, 11149, {})
        self.assertEqual(d_up[31148][0]["act_id"], 9800101)
        d_buy, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9800101})
        self.assertEqual(d_buy[31002][0]["success"], 1)
        self.assertEqual(self._call(mw._handle_11002_charge_item, 11002, {"id": 9800101})[0][31002][0]["success"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
