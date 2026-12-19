"""Unit tests for recruit, bag/item-use/shop, and mail/welfare handlers."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import config_loader
import handlers
import mock_ws
import player_state
import proto_schema

PROTOBUF_JS_PATH = r"E:\com\山海经\client\js\protobuf.min_395f6631.js"
PROTO_FILE_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


def _decode_packets(packets: list[tuple[str, int, bytes]]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for _kind, mid, body in packets:
        out.setdefault(mid, []).append(proto_schema.decode_by_id(mid, body))
    return out


class EconomySubsystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.uid = "test_econ_tmp_001"
        self.save_path = player_state._save_path(self.uid)
        if os.path.exists(self.save_path):
            os.remove(self.save_path)
        self.sess = _DummySession(self.uid)
        self.handlers: dict[int, object] = {}
        handlers.register_all(self.handlers)
        player_state.load_player(self.uid)

    def tearDown(self) -> None:
        if os.path.exists(self.save_path):
            os.remove(self.save_path)

    def _call(self, msg_id: int, payload: dict | None = None) -> tuple[list[tuple[str, int, bytes]], dict[int, list[dict]]]:
        fn = self.handlers.get(msg_id)
        self.assertIsNotNone(fn, f"Handler {msg_id} not registered")
        body = proto_schema.encode_by_id(msg_id, payload or {})
        pkts = fn(self.sess, body)  # type: ignore[operator]
        return pkts, _decode_packets(pkts)

    def test_01_handlers_registered_in_mock_ws(self) -> None:
        expected_ids = [
            10601, 10602, 10603, 10604, 10605, 10606,
            11118, 11119, 11120, 11121, 11128, 11129, 11130, 11131, 11132,
            11136, 11137, 11138, 11139, 11140, 11141, 11142,
            10101, 10102, 10110, 11509, 11513, 11514, 11515, 11523, 11524, 11525,
            11557, 11558, 11559, 11560, 11575,
            11401, 11402, 11403, 11404, 11405, 11406, 11407, 11408,
            19301, 19302, 19303, 19304, 19305,
            11201, 11202,
            10801, 10802, 10803, 10804, 10805, 10806, 10807,
            11001, 11002, 11003, 11004, 11005, 11006, 11007, 11008, 11009, 11010, 11011, 11012, 11530,
            11107, 11111, 11114, 11134, 11135, 11143, 11144, 11145, 11150, 11151, 11152,
            11308, 11309, 11315, 13601, 13602,
            17501, 17502, 17503, 17504, 17505, 17506, 17507, 17508, 17509, 17601,
            17701, 17702, 17703, 17704, 17705,
            17801, 17802, 17803, 17804, 17805, 17806, 17807, 17809,
            16802, 16803, 16804, 16805, 16806, 16807, 16808, 16809,
            16811, 16812, 16813, 16814, 16815, 16816, 16819, 16820, 16821, 16822, 16823,
        ]
        for mid in expected_ids:
            self.assertIn(mid, self.handlers)
            self.assertIn(mid, mock_ws.HANDLERS)

    def test_02_recruit_info_pull_pity_and_jinhua(self) -> None:
        _, dec_info = self._call(10601, {"msg": 1, "act_id": 0})
        info = dec_info[30601][0]
        self.assertEqual(info["point"], 0)
        self.assertEqual(dict((x["key"], x["value"]) for x in info["time_list"]).get("1"), 0)

        before = player_state.load_player(self.uid)
        before_partners = len(before["partners"])
        before_jade = int(before["currencies"]["200000003"])

        # Free single pull on pool 1 (no jade cost)
        _, dec1 = self._call(10602, {"type": 1, "num": 1, "check": 0})
        r1 = dec1[30602][0]
        self.assertEqual(len(r1["result_list"]), 1)
        self.assertGreater(r1["last_time"], 0)
        self.assertIn(50004, dec1)
        self.assertIn(50006, dec1)
        self.assertIn(50002, dec1)

        mid_state = player_state.load_player(self.uid)
        self.assertEqual(len(mid_state["partners"]), before_partners + 1)
        self.assertEqual(int(mid_state["currencies"]["200000003"]), before_jade)

        # 10-pull on pool 1 deducts 2000 jade and adds 10 partners + 200 points
        _, dec10 = self._call(10602, {"type": 1, "num": 10, "check": 1})
        r10 = dec10[30602][0]
        self.assertEqual(len(r10["result_list"]), 10)
        after = player_state.load_player(self.uid)
        self.assertEqual(len(after["partners"]), before_partners + 11)
        self.assertEqual(int(after["currencies"]["200000003"]), before_jade - 2000)
        self.assertEqual(int(after["recruit"]["points"]), 220)

        # Tip10 & Evolution (10606, 10603, 10604, 10605)
        _, dec_tip = self._call(10606, {"type": 1})
        self.assertEqual(dec_tip[30606][0]["state"], 1)

        _, dec_act = self._call(10604, {"uid": "p_1001", "point_id": 101})
        self.assertEqual(dec_act[30604][0]["point_id"], 101)
        _, dec_jh = self._call(10603, {"uid": "p_1001"})
        self.assertIn("101", dec_jh[30603][0]["lists"])
        _, dec_rst = self._call(10605, {"uid": "p_1001", "leve_num": 1})
        self.assertEqual(dec_rst[30603][0]["lists"], [])

        # Points summon (pool 4)
        def _give_pts(st: dict) -> None:
            st["recruit"]["points"] = 1000
            st["currencies"]["200000005"] = 1500
            player_state.add_item(st, 203000001, count=15)
        player_state.mutate_player(self.uid, _give_pts)
        _, dec_pt = self._call(10602, {"type": 4, "num": 1})
        self.assertEqual(len(dec_pt[30602][0]["result_list"]), 1)
        self.assertEqual(player_state.load_player(self.uid)["recruit"]["points"], 0)

        # Normal pool (pool 2 free + 10-pull) & Friendship pool (pool 3 single + 10-pull)
        _, dec_p2_free = self._call(10602, {"type": 2, "num": 1})
        self.assertEqual(len(dec_p2_free[30602][0]["result_list"]), 1)
        _, dec_p2_10 = self._call(10602, {"type": 2, "num": 10})
        self.assertEqual(len(dec_p2_10[30602][0]["result_list"]), 10)
        _, dec_p3_1 = self._call(10602, {"type": 3, "num": 1})
        self.assertEqual(len(dec_p3_1[30602][0]["result_list"]), 1)
        _, dec_p3_10 = self._call(10602, {"type": 3, "num": 10})
        self.assertEqual(len(dec_p3_10[30602][0]["result_list"]), 10)

        st_rec = player_state.load_player(self.uid)
        self.assertEqual(int(st_rec["currencies"]["200000005"]), 400)
        self.assertEqual(int(st_rec["recruit"]["total_pulls"]), 34)
        self.assertEqual(int(st_rec["tasks"]["daily_progress"]["recruit"]), 34)
        self.assertEqual(int(st_rec["tasks"]["daily_progress"]["4"]), 34)
        for p in st_rec["partners"]:
            self.assertIn(int(p["cid"]), st_rec["partner_haveall"])

    def test_03_bag_use_item_decompose_and_shop(self) -> None:
        _, dec_bag = self._call(10101, {"type": 0})
        items = dec_bag[50003][0]["items"]
        self.assertGreater(len(items), 0)
        self._call(10102, {"type": 1, "item_id": 1})
        _, dec_cnt = self._call(10110, {"item_id": 205000300})
        self.assertEqual(dec_cnt[30110][0]["item_val"], 50)

        # Open 3-star random spirit 205000300 (consumes 20 -> 30 left, adds 3-star partner)
        before_st = player_state.load_player(self.uid)
        before_p_cnt = len(before_st["partners"])
        _, dec_use = self._call(11509, {"cid": 205000300, "count": 1, "ext": "1"})
        self.assertEqual(dec_use[31509][0]["success"], 1)
        self.assertEqual(dec_use[31509][0]["left_count"], 30)
        self.assertIn(50006, dec_use)
        self.assertIn(50004, dec_use)

        after_st = player_state.load_player(self.uid)
        self.assertEqual(len(after_st["partners"]), before_p_cnt + 1)
        new_p = after_st["partners"][-1]
        partner_cfg = config_loader.get_table("partnerConfig")
        self.assertEqual(int(partner_cfg[str(new_p["cid"])]["quality"]), 3)

        # Grant resource box 202000001 and open 2 of them -> +20000 灵石
        def _add_box(st: dict) -> None:
            player_state.add_item(st, 202000001, count=2)
            player_state.add_item(st, 205000500, count=50)
        st_box = player_state.mutate_player(self.uid, _add_box)
        stone_before = int(st_box["currencies"]["200000002"])
        _, dec_box = self._call(11509, {"cid": 202000001, "count": 2, "ext": "1"})
        self.assertEqual(dec_box[31509][0]["success"], 1)
        self.assertEqual(
            int(player_state.load_player(self.uid)["currencies"]["200000002"]),
            stone_before + 20000,
        )

        # Batch synthesis via cid_list
        _, dec_batch = self._call(11509, {"cid": 1, "count": 1, "ext": "1", "value": "1", "cid_list": "205000500#1"})
        self.assertEqual(dec_batch[31509][0]["success"], 1)

        # Material pack (202000041 -> dropConfig 202000016: +1M 灵石 & +1M 修为丹), equip set box (202210501 -> 4 equip pieces), fixed shard (205010103)
        def _add_wave2b_items(st: dict) -> None:
            player_state.add_item(st, 202000041, count=1)
            player_state.add_item(st, 202210501, count=1)
            player_state.add_item(st, 205010103, count=20)
        st_w2 = player_state.mutate_player(self.uid, _add_wave2b_items)
        st_stone_pre = int(st_w2["currencies"]["200000002"])
        st_dan_pre = int(st_w2["currencies"]["200000009"])
        eq_count_pre = sum(1 for it in st_w2["bag"] if int(it.get("type", 0)) == 2)

        _, dec_mat = self._call(11509, {"cid": 202000041, "count": 1, "ext": "1"})
        self.assertEqual(dec_mat[31509][0]["success"], 1)
        st_post_mat = player_state.load_player(self.uid)
        self.assertEqual(int(st_post_mat["currencies"]["200000002"]), st_stone_pre + 1_000_000)
        self.assertEqual(int(st_post_mat["currencies"]["200000009"]), st_dan_pre + 1_000_000)

        _, dec_eqbox = self._call(11509, {"cid": 202210501, "count": 1, "ext": "1"})
        self.assertEqual(dec_eqbox[31509][0]["success"], 1)
        st_post_eq = player_state.load_player(self.uid)
        eq_count_post = sum(1 for it in st_post_eq["bag"] if int(it.get("type", 0)) == 2)
        self.assertEqual(eq_count_post, eq_count_pre + 4)

        _, dec_fix = self._call(11509, {"cid": 205010103, "count": 1, "ext": "1"})
        self.assertEqual(dec_fix[31509][0]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["partners"][-1]["cid"]), 12010103)

        # Verify 200000001 exp auto-levelup compatibility with 50002 role sync
        lv_before = int(player_state.load_player(self.uid)["role"]["level"])
        st_lv = player_state.mutate_player(self.uid, lambda s: player_state.modify_currency(s, 200000001, 5_000_000))
        self.assertGreater(int(st_lv["role"]["level"]), lv_before)

        # Decompose item 201000002 x5
        _, dec_fj = self._call(11525, {"cid": 201000002, "item_num": 5})
        self.assertIn(50006, dec_fj)
        self._call(11514, {"cid": 201000002})

        # Shop info all (11401 with empty shop_id must exclude invalid shops lacking label_big)
        _, dec_shop_all = self._call(11401, {"msg": 1, "shop_id": ""})
        shop_cur = (config_loader.get_table("shopCurrencyConfig") or {}).get("shop", {})
        all_shopdatas = dec_shop_all[31401][0]["shopdatas"]
        all_sids = {sd["shopid"] for sd in all_shopdatas}
        self.assertIn("1010", all_sids)
        self.assertIn("1021", all_sids)
        for bad_sid in ("4001", "9000", "9003", "9101", "9102", "9103", "9104"):
            self.assertNotIn(bad_sid, all_sids)
        for sd in all_shopdatas:
            sid = sd["shopid"]
            if sid in ("8002", "9006"):
                continue
            self.assertIn(sid, shop_cur)
            self.assertTrue(
                shop_cur[sid].get("label_big") is not None
                or sid in ("9001", "9002", "9008", "9010", "9011")
            )

        # Shop info (11401), buy (11402), refresh (11403), buybyid (11404), activity shop (11405)
        _, dec_shop = self._call(11401, {"msg": 1, "shop_id": "1010"})
        sdata = dec_shop[31401][0]["shopdatas"][0]
        self.assertEqual(sdata["shopid"], "1010")
        item_1010010 = next(it for it in sdata["items"] if it["id"] == 1010010)
        self.assertEqual(item_1010010["num"], 5)  # limit=5

        jade_pre = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_buy = self._call(11402, {"id": 1010010, "num": 2, "istips": 0, "type": 1})
        self.assertEqual(dec_buy[31402][0]["success"], 1)
        st_post_buy = player_state.load_player(self.uid)
        self.assertEqual(int(st_post_buy["currencies"]["200000003"]), jade_pre - 120)

        _, dec_shop2 = self._call(11401, {"msg": 1, "shop_id": "1010"})
        item_1010010_after = next(it for it in dec_shop2[31401][0]["shopdatas"][0]["items"] if it["id"] == 1010010)
        self.assertEqual(item_1010010_after["num"], 3)

        # Non-refreshable shop 1010 must reject 11403 without resetting stock; refreshable 9001 succeeds
        _, dec_upd = self._call(11403, {"shopid": "1010", "typenum": 1})
        item_1010010_keep = next(it for it in dec_upd[31403][0]["shopdata"]["items"] if it["id"] == 1010010)
        self.assertEqual(item_1010010_keep["num"], 3)
        _, dec_upd_9001 = self._call(11403, {"shopid": "9001", "typenum": 1})
        self.assertEqual(dec_upd_9001[31403][0]["shopdata"]["shopid"], "9001")

        _, dec_byid = self._call(11404, {"itemid": 1010010, "num": 1})
        self.assertEqual(dec_byid[31402][0]["success"], 1)
        # Over-buy beyond limit (bought=1, limit=5 -> buying 5 more fails) & zero qty fails
        _, dec_over = self._call(11402, {"id": 1010010, "num": 5, "istips": 0, "type": 1})
        self.assertEqual(dec_over[31402][0]["success"], 0)
        _, dec_zero = self._call(11402, {"id": 1010010, "num": 0, "istips": 0, "type": 1})
        self.assertEqual(dec_zero[31402][0]["success"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["tasks"]["daily_progress"]["shop_buy"]), 3)
        _, dec_act_shop = self._call(11405, {"shop_id": "1021"})
        self.assertEqual(dec_act_shop[31405][0]["shop_data"]["shopid"], "1021")

        # Wave 3B: OpenYuanBox (11406), Shop_Yijie (11407), Shop_Auto (11408)
        jade_yb = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_yb = self._call(11406, {"type": 2, "box_id": "201000025"})
        self.assertEqual(dec_yb[31406][0]["box_id"], "201000025")
        self.assertGreater(len(dec_yb[31406][0]["awards"]), 0)
        self.assertIn(50006, dec_yb)
        self.assertLessEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_yb)

        _, dec_yj = self._call(11407, {"msg": 1})
        self.assertEqual(dec_yj[31407][0]["success"], 1)
        self.assertGreater(len(dec_yj[31407][0]["open_list"]), 0)

        _, dec_asave = self._call(11408, {"shop_id": "1010", "type": 2, "info": "1010010"})
        self.assertEqual(dec_asave[31408][0]["auto_info"], "1010010")
        _, dec_aqry = self._call(11408, {"shop_id": "1010", "type": 1})
        self.assertEqual(dec_aqry[31408][0]["auto_info"], "1010010")
        _, dec_aexec = self._call(11408, {"shop_id": "1010", "type": 3})
        self.assertIn(50006, dec_aexec)

        # Wave 3B: 10110/10101 inscription metadata & rare boxes (202060002 fabao box, 202000047 redbag, 203000007 egg)
        def _seed_rare(st: dict) -> None:
            eq = next(it for it in st["bag"] if int(it.get("type", 0)) == 2)
            st.setdefault("equip_inscriptions", {})[str(eq["uid"])] = 1
            player_state.add_item(st, 202060002, count=1)
            player_state.add_item(st, 202000047, count=1)
            player_state.add_item(st, 203000007, count=1)
        st_rare = player_state.mutate_player(self.uid, _seed_rare)
        eq_cid_chk = next(int(it["cid"]) for it in st_rare["bag"] if int(it.get("type", 0)) == 2)
        _, dec_info_ins = self._call(10110, {"item_id": eq_cid_chk})
        self.assertIn("equip_inscriptions", dec_info_ins[30110][0]["ext"])
        car_pre = sum(1 for it in st_rare["bag"] if int(it.get("type", 0)) == 3)
        _, dec_fb = self._call(11509, {"cid": 202060002, "count": 1, "ext": "1"})
        self.assertEqual(dec_fb[31509][0]["success"], 1)
        self.assertEqual(sum(1 for it in player_state.load_player(self.uid)["bag"] if int(it.get("type", 0)) == 3), car_pre + 1)
        _, dec_rb = self._call(11509, {"cid": 202000047, "count": 1, "ext": "1"})
        self.assertEqual(dec_rb[31509][0]["success"], 1)
        p_pre_egg = len(player_state.load_player(self.uid)["partners"])
        _, dec_egg = self._call(11509, {"cid": 203000007, "count": 1, "ext": "1"})
        self.assertEqual(dec_egg[31509][0]["success"], 1)
        self.assertEqual(len(player_state.load_player(self.uid)["partners"]), p_pre_egg + 1)

    def test_04_dianjin_mail_and_welfare_vip(self) -> None:
        # DianJin info & claim
        _, dec_dj = self._call(11201, {"msg": [1]})
        dj_map = {x["key"]: x["value"] for x in dec_dj[31201][0]["dj_list"]}
        self.assertEqual(dj_map["1"], 3)
        stone_pre = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        _, dec_dj_get = self._call(11202, {"uid": "1"})
        self.assertEqual(dec_dj_get[31202][0]["info"]["value"], 2)
        self.assertGreater(int(player_state.load_player(self.uid)["currencies"]["200000002"]), stone_pre)

        # Mail list, read, single receive, all receive, del read, single del
        _, dec_ml = self._call(10801, {"msg": 1})
        mails = dec_ml[30801][0]["mail_list"]
        self.assertEqual(len(mails), 3)
        self.assertEqual(mails[0]["check_state"], 1)
        self.assertEqual(mails[0]["get_state"], 1)

        _, dec_read = self._call(10806, {"uid": "mail_1001"})
        self.assertEqual(dec_read[30806][0]["uid"], "mail_1001")
        _, dec_recv = self._call(10804, {"uid": "mail_1001"})
        self.assertEqual(dec_recv[30804][0]["uid"], "mail_1001")
        self.assertIn(50006, dec_recv)

        jade_pre = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_all = self._call(10803, {"msg": 1, "type": 1})
        self.assertEqual(dec_all[30803][0]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_pre + 8888)

        _, dec_delread = self._call(10802, {"msg": 1, "type": 1})
        self.assertEqual(len(dec_delread[30802][0]["mail_list"]), 0)

        # Re-add one mail and test single delete
        def _add_m(st: dict) -> None:
            st["mails"].append({"id": "mail_tmp", "title": "t", "content": "c", "time": 1700000000, "read": 0, "got": 0, "awards": []})
        player_state.mutate_player(self.uid, _add_m)
        _, dec_del1 = self._call(10805, {"uid": "mail_tmp"})
        self.assertEqual(dec_del1[30805][0]["uid"], "mail_tmp")
        self.assertEqual(len(player_state.load_player(self.uid)["mails"]), 0)

        # Charge / Gift / Tequan / VIP / VipRebate
        _, dec_ci = self._call(11001, {"msg": 1})
        self.assertGreater(len(dec_ci[31001][0]["states"]), 0)
        jade_before_chg = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_cb = self._call(11002, {"id": 1})
        self.assertEqual(dec_cb[31002][0]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_before_chg + 120)

        _, dec_gi = self._call(11003, {"msg": 1})
        self.assertTrue(any(x["key"] == "meirili" for x in dec_gi[31003][0]["infos"]))
        _, dec_gg = self._call(11004, {"msg": 1, "type": 1})
        self.assertEqual(dec_gg[31004][0]["success"], 1)

        _, dec_ti = self._call(11005, {"msg": 1})
        self.assertIn("1#", dec_ti[31005][0]["get_count"])
        _, dec_tb = self._call(11006, {"key": "1"})
        self.assertEqual(dec_tb[31006][0]["success"], 1)
        _, dec_tgg = self._call(11011, {"msg": 1})
        self.assertEqual(dec_tgg[31011][0]["success"], 1)
        _, dec_tgg_dup = self._call(11011, {"msg": 1})
        self.assertEqual(dec_tgg_dup[31011][0]["success"], 0)
        # Numbered libao tier claim (11004 type=2) & daily duplicate block (type=1)
        _, dec_gg_dup = self._call(11004, {"msg": 1, "type": 1})
        self.assertEqual(dec_gg_dup[31004][0]["success"], 0)
        _, dec_gg_t2 = self._call(11004, {"msg": 1, "type": 2})
        self.assertEqual(dec_gg_t2[31004][0]["success"], 1)

        # Wave 3B: BuyVip_Realm (11012 query -> buy realm 1 -> claim daily -> duplicate block)
        _, dec_rlm_q = self._call(11012, {"msg": 1})
        self.assertEqual(dec_rlm_q[31012][0]["is_daily"], 1)
        jade_rlm_pre = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_rlm_buy = self._call(11012, {"msg": 2, "realm": 1})
        self.assertIn("1#1", dec_rlm_buy[31012][0]["info"])
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_rlm_pre - 188)
        _, dec_rlm_day = self._call(11012, {"msg": 3})
        self.assertEqual(dec_rlm_day[31012][0]["is_daily"], 0)

        _, dec_vip = self._call(11007, {"msg": 1, "show_vip": 0})
        self.assertEqual(dec_vip[31007][0]["state_award"], 1)
        _, dec_vip_buy = self._call(11008, {"vip_id": 1})
        self.assertEqual(dec_vip_buy[31008][0]["success"], 1)
        # Duplicate VIP pack purchase blocked
        _, dec_vip_dup = self._call(11008, {"vip_id": 1})
        self.assertEqual(dec_vip_dup[31008][0]["success"], 0)
        _, dec_card = self._call(11009, {"msg": 1})
        self.assertEqual(dec_card[31009][0]["state"], 2)
        # Duplicate daily VIP card claim blocked
        _, dec_card_dup = self._call(11009, {"msg": 1})
        self.assertEqual(dec_card_dup[31009][0]["success"], 0)
        vexp_before = int(player_state.load_player(self.uid)["role"]["vip_exp"])
        jade_before_tb = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_testbuy = self._call(11010, {"itemid": 410})
        self.assertEqual(dec_testbuy[31010][0]["success"], 1)
        st_after_tb = player_state.load_player(self.uid)
        self.assertGreater(int(st_after_tb["role"]["vip_exp"]), vexp_before)
        self.assertGreater(int(st_after_tb["currencies"]["200000003"]), jade_before_tb)
        self.assertGreaterEqual(int(st_after_tb["tasks"]["daily_progress"]["dianjin"]), 1)
        _, dec_rebate = self._call(11530, {"msg": 1})
        self.assertEqual(dec_rebate[31530][0]["msg"], 1)

    def test_05_client_protobufjs_cross_decode(self) -> None:
        """Verify all economy/recruit/shop/mail/welfare responses decode cleanly in client protobuf.js."""
        samples: list[tuple[int, dict]] = [
            (10601, {"msg": 1, "act_id": 0}),
            (10602, {"type": 1, "num": 1, "check": 0}),
            (10603, {"uid": "p_1001"}),
            (10604, {"uid": "p_1001", "point_id": 101}),
            (10606, {"type": 1}),
            (10101, {"type": 0}),
            (10102, {"type": 1, "item_id": 1}),
            (10110, {"item_id": 205000300}),
            (11509, {"cid": 205000300, "count": 1, "ext": "1"}),
            (11401, {"msg": 1, "shop_id": "1010"}),
            (11402, {"id": 1010010, "num": 1, "istips": 0, "type": 1}),
            (11403, {"shopid": "1010", "typenum": 1}),
            (11405, {"shop_id": "1021"}),
            (11406, {"type": 1, "box_id": "201000025"}),
            (11407, {"msg": 1}),
            (11408, {"shop_id": "1010", "type": 1}),
            (11201, {"msg": [1]}),
            (11202, {"uid": "1"}),
            (10801, {"msg": 1}),
            (10806, {"uid": "mail_1001"}),
            (10804, {"uid": "mail_1001"}),
            (10803, {"msg": 1, "type": 1}),
            (10802, {"msg": 1, "type": 1}),
            (10805, {"uid": "nonexistent"}),
            (11001, {"msg": 1}),
            (11002, {"id": 1}),
            (11003, {"msg": 1}),
            (11004, {"msg": 1, "type": 1}),
            (11005, {"msg": 1}),
            (11006, {"key": "1"}),
            (11007, {"msg": 1, "show_vip": 0}),
            (11008, {"vip_id": 1}),
            (11009, {"msg": 1}),
            (11010, {"itemid": 410}),
            (11011, {"msg": 1}),
            (11012, {"msg": 1}),
            (11530, {"msg": 1}),
            (11118, {"act_id": 1001}),
            (11119, {"id": 1001}),
            (11120, {"id": 1001, "infos": [("wish", "10101001_10101002")]}),
            (11121, {"cid_list": "10101001", "act_id": 1001}),
            (11132, {"act_id": 1001, "params": "1"}),
            (11524, {"cid": 205000300, "count": 1, "ext": "1"}),
            (10807, {"type": 1, "msg": "cross decode test", "is_init": 0}),
            (11111, {"money": "200000003"}),
            (11143, {"id": 1001, "main_id": 100, "params": 0}),
            (11144, {"id": 3000101, "infos": [("idx", "1")], "main_id": 100}),
            (11145, {"code": 9001, "address": "A", "user_name": "B", "tel": "123"}),
            (11151, {"act_id": "central_1"}),
            (11152, {"playerid": "10001", "type": 1, "num": 1}),
            (11128, {"msg": 1}),
            (11130, {"type": 1, "id": 2}),
            (11131, {"game_id": 1, "level": 3}),
            (11134, {"wj_id": "wj_1"}),
            (11135, {"wj_id": "wj_1"}),
            (11136, {"act_id": 2001, "main_id": 20}),
            (11137, {"act_id": 2001, "main_id": 20}),
            (11138, {"act_id": 2001, "main_id": 20}),
            (11139, {"main_id": 20, "act_id": 2001, "team_id": "1", "type": 1, "cost_id": "200000003"}),
            (11140, {"msg": "加油"}),
            (11141, {"info": "1_1"}),
            (11315, {"id": "101"}),
            (11557, {"infos": "pack_1"}),
            (11558, {"fight_ids": "10101001#10201001"}),
            (19301, {"id": "1010101", "type": 1, "up_num": 1}),
            (19302, {"type": 1, "num": 2}),
            (19303, {"type": 1}),
            (19304, {"type": 1}),
            (19305, {"code_list": ["1010101"]}),
            (11308, {"infos": "你好客服", "to_player_id": "gm_1"}),
            (11309, {"to_playreid": "gm_1"}),
            (13601, {"msg": 1}),
            (13602, {"room_type": 1}),
            (17501, {"type": 2}),
            (17502, {"type": 2}),
            (17504, {"open": 1, "buy": 0}),
            (17505, {"type": 1, "stage": 1}),
            (17506, {"type": 1}),
            (17507, {"id": 1}),
            (17508, {"type": 1, "id": 1}),
            (17509, {"type": 1, "news": 0, "version": 1}),
            (17601, {"msg": 1}),
            (17701, {"msg": 1}),
            (17702, {"team_id": 1}),
            (17703, {"chapter": "1", "node": "1"}),
            (17704, {"chapter": "1", "node": "2"}),
            (17705, {"chapter": "1", "node": "2", "dot": "1"}),
            (17801, {"msg": 1}),
            (17802, {"msg": 1, "guess_id": "101"}),
            (17803, {"state": 1}),
            (17804, {"player_id": "10001"}),
            (17805, {"msg": 1}),
            (17806, {"msg": 1}),
            (17807, {"msg": 1}),
            (17809, {"type": 1, "target": 1}),
            (16802, {"msg": 1}),
            (16803, {"msg": 1}),
            (16804, {"count": 1}),
            (16805, {"msg": 1}),
            (16806, {"player_id": "100002"}),
            (16807, {"msg": 1}),
            (16808, {"type": 2, "task_id": "1"}),
            (16809, {"msg": 2, "shop_id": "1", "count": 1}),
            (16811, {"msg": 1}),
            (16812, {"msg": 1}),
            (16813, {"msg": 1}),
            (16814, {"player_id": "100002", "type": 1}),
            (16815, {"msg": 1}),
            (16816, {"playerid": "100002", "num": 2}),
            (16819, {"type": 1}),
            (16820, {"msg": 1}),
            (16821, {"typenum": 1}),
            (16822, {"type": 1, "rank": 1, "uid": "10001"}),
            (16823, {"video_id": "407016806"}),
        ]
        encoded_items: list[dict[str, str]] = []
        for req_id, req_payload in samples:
            pkts, _ = self._call(req_id, req_payload)
            for _kind, res_id, body in pkts:
                mname = proto_schema.get_msg_name(res_id)
                self.assertIsNotNone(mname, f"Unknown msg_id {res_id}")
                encoded_items.append({"name": mname, "b64": base64.b64encode(body).decode("ascii")})  # type: ignore[arg-type]

        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
let verified = 0;
for (const item of payload.items) {
  const Cls = Root[item.name];
  if (!Cls) throw new Error('Missing class in protobufjs: ' + item.name);
  const buf = Buffer.from(item.b64, 'base64');
  Cls.decode(buf);
  verified++;
}
console.log('VERIFIED_' + verified);
"""
        stdin_json = json.dumps({
            "pbPath": PROTOBUF_JS_PATH,
            "protoPath": PROTO_FILE_PATH,
            "items": encoded_items,
        })
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=stdin_json,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node verify failed: {proc.stderr}\n{proc.stdout}")
        self.assertIn(f"VERIFIED_{len(encoded_items)}", proc.stdout)

    def test_06_wave4b_theme_split_and_activities(self) -> None:
        # Theme recruit wish list (11120 / 11121) + boosted 10602 pull
        _, dec_theme1 = self._call(11120, {"id": 8801, "infos": [("wish", "10101001_10101002")]})
        self.assertEqual(dec_theme1[31120][0]["id"], 8801)
        _, dec_theme2 = self._call(11121, {"cid_list": "10101001_10101002", "act_id": 8802})
        self.assertEqual(dec_theme2[31121][0]["act_id"], 8802)
        st = player_state.load_player(self.uid)
        self.assertEqual(st["theme_recruit"]["theme_id"], 8802)
        self.assertEqual(st["theme_recruit"]["wish_cids"], [10101001, 10101002])

        _, dec_form = self._call(11118, {"act_id": 8802})
        self.assertEqual(dec_form[31118][0]["act_id"], 8802)
        _, dec_wufu = self._call(11119, {"id": 8803})
        self.assertEqual(dec_wufu[31119][0]["success"], 1)
        _, dec_act_p = self._call(11132, {"act_id": 8802, "params": "0"})
        self.assertEqual(dec_act_p[31132][0]["act_id"], 8802)

        # 11524 form item + 11559 common gift + 11560/11575 split
        def _seed_bag(state: dict) -> None:
            player_state.add_item(state, 205000300, 1)
            player_state.add_item(state, 201000010, 4)

        player_state.mutate_player(self.uid, _seed_bag)
        _, dec_form_use = self._call(11524, {"cid": 205000300, "count": 1, "ext": "1"})
        self.assertEqual(dec_form_use[31524][0]["success"], 1)
        self.assertIn(50006, dec_form_use)

        # Invalid gift_id=999999 and paid recharge id=1 must NOT grant free diamonds; valid GiftPromoteConfig id=3 grants once
        self.assertEqual(self._call(11559, {"id": 999999})[1], {})
        self.assertEqual(self._call(11559, {"id": 1})[1], {})
        _, dec_cgift = self._call(11559, {"id": 3})
        self.assertIn(50006, dec_cgift)
        _, dec_cgift_dup = self._call(11559, {"id": 3})
        self.assertEqual(dec_cgift_dup, {})

        before_split = player_state.load_player(self.uid)
        stone_before = int(before_split["currencies"]["200000002"])
        target_uid = next(
            it["uid"] for it in before_split["bag"] if int(it.get("cid", 0)) == 201000010
        )
        _, dec_fsplit = self._call(11560, {"uid_list": [f"{target_uid}#1"]})
        self.assertIn(50002, dec_fsplit)
        _, dec_csplit = self._call(11575, {"cid_list": ["201000010#1"]})
        self.assertIn(50002, dec_csplit)
        after_split = player_state.load_player(self.uid)
        self.assertGreater(int(after_split["currencies"]["200000002"]), stone_before)

        # Mail edit, money query, activity info/award, manghe post, central activity
        _, dec_medit = self._call(10807, {"type": 2, "msg": "great game", "is_init": 0})
        self.assertEqual(dec_medit[30807][0]["type"], 2)
        _, dec_money = self._call(11111, {"money": "200000003"})
        self.assertGreater(dec_money[31111][0]["money"], 0)

        _, dec_ainfo = self._call(11143, {"id": 3000101, "main_id": 50, "params": 0})
        self.assertEqual(dec_ainfo[31143][0]["id"], 3000101)
        _, dec_aaw = self._call(11144, {"id": 3000101, "infos": [("day", "1")], "main_id": 50})
        self.assertEqual(dec_aaw[31144][0]["success"], 1)
        self.assertIn(50006, dec_aaw)
        _, dec_aaw_dup = self._call(11144, {"id": 3000101, "infos": [("day", "1")], "main_id": 50})
        self.assertEqual(dec_aaw_dup[31144][0]["success"], 0)
        # Unknown act_id not in activityConfig rejected cleanly
        _, dec_aaw_bad = self._call(11144, {"id": 5001, "infos": [("day", "1")], "main_id": 50})
        self.assertEqual(dec_aaw_bad[31144][0]["success"], 0)

        _, dec_mh = self._call(11145, {"code": 777, "address": "Road 1", "user_name": "Tester", "tel": "13800000000"})
        self.assertEqual(dec_mh[31145][0]["act_id"], 777)
        self.assertEqual(dec_mh[31145][0]["state"], "1#0")
        self.assertIn(50006, dec_mh)

        _, dec_cinfo = self._call(11151, {"act_id": "central_main"})
        self.assertEqual(dec_cinfo[31151][0]["dlc"], "central_main")
        _, dec_cget = self._call(11152, {"playerid": "10001", "type": 3, "num": 2})
        self.assertEqual(dec_cget[31152][0]["success"], 1)
        self.assertIn(50006, dec_cget)

    def test_07_wave5b_minigames_zhuchuang_treasure_and_fight(self) -> None:
        # Mini-games & show client
        _, dec_sc = self._call(11128, {"msg": 1})
        self.assertEqual(dec_sc[31128][0]["act_id"], 1001)
        _, dec_dev = self._call(11129, {"point": 25})
        self.assertIn(50006, dec_dev)
        _, dec_comp = self._call(11130, {"type": 2, "id": 3})
        self.assertEqual(dec_comp[31130][0]["onekey"], 1)
        self.assertIn(50006, dec_comp)
        _, dec_mglv = self._call(11131, {"game_id": 1, "level": 4})
        self.assertEqual(dec_mglv[31131][0]["level"], 4)

        # Zhuchuang activity loop
        _, dec_zc_info = self._call(11136, {"act_id": 3001, "main_id": 30})
        self.assertEqual(dec_zc_info[31136][0]["act_id"], 3001)
        _, dec_zc_match = self._call(11137, {"act_id": 3001, "main_id": 30})
        self.assertTrue(len(dec_zc_match[31137][0]["match"]["tensa"]) >= 1)
        _, dec_zc_pk_pre = self._call(11138, {"act_id": 3001, "main_id": 30})
        self.assertEqual(dec_zc_pk_pre[31138][0]["suc"], 0)
        _, dec_zc_vote = self._call(11139, {"main_id": 30, "act_id": 3001, "team_id": "1", "type": 1, "cost_id": "200000003"})
        self.assertIn("85#101#", dec_zc_vote[31139][0]["team_info"])
        _, dec_zc_pk = self._call(11138, {"act_id": 3001, "main_id": 30})
        self.assertEqual(dec_zc_pk[31138][0]["suc"], 1)
        _, dec_zc_send = self._call(11140, {"msg": "全服第一"})
        self.assertEqual(dec_zc_send[31140][0]["success"], 1)
        _, dec_zc_zan = self._call(11141, {"info": "team_1"})
        self.assertEqual(dec_zc_zan[31141][0]["info"], "team_1")
        _, dec_zc_aw = self._call(11142, {"act_id": 3001, "main_id": 30})
        self.assertIn(50006, dec_zc_aw)

        # Wenjuan, Ad, Redbag, Misc, and 11558 real fight
        self._call(11107, {"id": 3001})
        _, dec_wj_send = self._call(11114, {"main_id": 10, "act_id": 101, "cons": [{"p_id": "1", "answers": [("1", "A")]}]})
        self.assertIn(50006, dec_wj_send)
        _, dec_wj_det = self._call(11134, {"wj_id": "wj_99"})
        self.assertEqual(dec_wj_det[31134][0]["wj_id"], "wj_99")
        _, dec_wj_aw = self._call(11135, {"wj_id": "wj_99"})
        self.assertEqual(dec_wj_aw[31135][0]["state"], 2)
        self.assertIn(50006, dec_wj_aw)

        _, dec_ad = self._call(11150, {"params": "reward_video_1"})
        self.assertIn(50006, dec_ad)
        _, dec_rb = self._call(11315, {"id": "88"})
        self.assertEqual(dec_rb[31315][0]["success"], 1)
        self.assertIn(50006, dec_rb)

        self._call(11513, {"province": 440000, "city": 440100})
        self._call(11515, {"cid": "10101001", "type": 1, "channel": 2, "player_id": "10001"})
        self._call(11523, {"open_id": "wx_open_1", "infos": [1, 2]})
        _, dec_wx = self._call(11557, {"infos": "order_1"})
        self.assertEqual(dec_wx[31557][0]["charge"], 6)
        _, dec_cfight = self._call(11558, {"fight_ids": "10101001,10201001"})
        self.assertIn(50001, dec_cfight)

        # 19301~19305 Treasures & power boost check
        before_tr = player_state.load_player(self.uid)
        power_before = sum(int(p.get("power", 0)) for p in before_tr.get("partners", []))

        _, dec_tr_get = self._call(19302, {"type": 1, "num": 2})
        self.assertEqual(len(dec_tr_get[39302][0]["result_list"]), 2)
        self.assertIn(50004, dec_tr_get)
        _, dec_tr_up = self._call(19301, {"id": "1010101", "type": 1, "up_num": 2})
        self.assertTrue(len(dec_tr_up[39301][0]["data"]) >= 1)
        self.assertIn(50004, dec_tr_up)
        _, dec_tr_news = self._call(19303, {"type": 1})
        self.assertTrue(len(dec_tr_news[39303][0]["news"]) >= 1)
        _, dec_tr_attr = self._call(19304, {"type": 1})
        self.assertGreater(dec_tr_attr[39304][0]["lv"], 1)

        mid_tr = player_state.load_player(self.uid)
        power_after = sum(int(p.get("power", 0)) for p in mid_tr.get("partners", []))
        self.assertGreater(power_after, power_before)

        _, dec_tr_split = self._call(19305, {"code_list": ["1010101"]})
        self.assertEqual(dec_tr_split[39305][0]["success"], 1)
        self.assertIn(50006, dec_tr_split)

    def test_08_wave6b_customer_ktv_greek_temple_and_fire(self) -> None:
        # Customer & KTV
        _, dec_cs = self._call(11308, {"infos": "需要帮助", "to_player_id": "gm_0"})
        self.assertEqual(dec_cs[31308][0]["infos"]["content"], "需要帮助")
        _, dec_co = self._call(11309, {"to_playreid": "gm_0"})
        self.assertTrue(len(dec_co[31309][0]["chats"]) >= 1)

        _, dec_ktv1 = self._call(13601, {"msg": 1})
        self.assertTrue(len(dec_ktv1[33601][0]["ktv_list"]) >= 1)
        _, dec_ktv2 = self._call(13602, {"room_type": 1})
        self.assertEqual(dec_ktv2[33602][0]["room_type"], 1)

        # Greek & GodsTemple + power boost
        _, dec_gt = self._call(17501, {"type": 3})
        self.assertEqual(dec_gt[37501][0]["type"], 3)
        _, dec_go = self._call(17502, {"type": 3})
        self.assertEqual(dec_go[37502][0]["state"], 1)
        # Missing bag target uid="g_1" must be rejected without granting free 50 jade; real bag equip succeeds
        _, dec_gop_bad = self._call(17503, {"type": 1, "uid": "g_1", "num": 1, "untie": ["1"]})
        self.assertNotIn(50006, dec_gop_bad)
        g_real_uid: list[str] = []
        player_state.mutate_player(
            self.uid,
            lambda st: g_real_uid.append(str(player_state.add_item(st, 250010101, count=1, item_type=2)["uid"])),
        )
        _, dec_gop = self._call(17503, {"type": 3, "uid": "", "num": 0, "untie": [g_real_uid[0]]})
        self.assertIn(50006, dec_gop)

        _, dec_pvp_open = self._call(17504, {"open": 1, "buy": 2})
        self.assertEqual(dec_pvp_open[37504][0]["my_buy"], 2)
        _, dec_pvp_info = self._call(17505, {"type": 1, "stage": 2})
        self.assertTrue(len(dec_pvp_info[37505][0]["arr"]) >= 1)
        _, dec_pvp_fight = self._call(17507, {"id": 12})
        self.assertIn(50001, dec_pvp_fight)
        _, dec_pvp_rep = self._call(17506, {"type": 1})
        self.assertTrue(len(dec_pvp_rep[37506][0]["reports"]) >= 1)
        _, dec_gnotice = self._call(17508, {"type": 1, "id": 1})
        self.assertEqual(dec_gnotice[37508][0]["day"], 1)
        _, dec_gann = self._call(17509, {"type": 2})
        self.assertEqual(dec_gann[37509][0]["state"], "2_1")
        _, dec_gsh = self._call(17601, {"msg": 1})
        self.assertEqual(dec_gsh[37601][0]["type"], 1)

        before_gt = player_state.load_player(self.uid)
        power_before = sum(int(p.get("power", 0)) for p in before_gt.get("partners", []))

        _, dec_tinfo = self._call(17701, {"msg": 1})
        self.assertEqual(dec_tinfo[37701][0]["chapter"], "1")
        _, dec_thp = self._call(17702, {"team_id": 1})
        self.assertTrue(len(dec_thp[37702][0]["team_list"]) >= 1)
        _, dec_tplay = self._call(17704, {"chapter": "1", "node": "3"})
        self.assertIn(50004, dec_tplay)
        _, dec_tact = self._call(17705, {"chapter": "1", "node": "3", "dot": "dot_2"})
        self.assertEqual(dec_tact[37705][0]["state"], 1)
        self.assertIn(50004, dec_tact)
        _, dec_trec = self._call(17703, {"chapter": "1", "node": "3"})
        self.assertIn("dot_2", dec_trec[37703][0]["record"])

        after_gt = player_state.load_player(self.uid)
        power_after = sum(int(p.get("power", 0)) for p in after_gt.get("partners", []))
        self.assertGreater(power_after, power_before)
        self.assertGreater(after_gt["greek_temple"]["temple_lv"], 1)

        # Fire festival (17801~17807, 17809)
        _, dec_fguess = self._call(17802, {"msg": 1, "guess_id": "fire_win_1"})
        self.assertEqual(dec_fguess[37802][0]["success"], 1)
        _, dec_fzan = self._call(17804, {"player_id": "npc_fire_2"})
        self.assertIn(50006, dec_fzan)
        _, dec_finfo = self._call(17801, {"msg": 1})
        self.assertGreater(dec_finfo[37801][0]["zan_num"], 0)
        _, dec_fmy = self._call(17803, {"state": 1})
        self.assertEqual(dec_fmy[37803][0]["enter"], 1)
        _, dec_fmatch = self._call(17805, {"msg": 1})
        self.assertEqual(dec_fmatch[37805][0]["have"], 1)
        _, dec_frec = self._call(17806, {"msg": 1})
        self.assertEqual(dec_frec[37806][0]["success"], 1)
        _, dec_frule = self._call(17807, {"msg": 1})
        self.assertGreater(dec_frule[37807][0]["timer"], 0)
        _, dec_fginfo = self._call(17809, {"type": 1, "target": 2})
        self.assertEqual(dec_fginfo[37809][0]["target"], 2)

    def test_09_wave7b_tournament_and_huanyu(self) -> None:
        _, dec_info = self._call(16802, {"msg": 1})
        self.assertEqual(dec_info[36802][0]["join"], 1)
        _, dec_sh = self._call(16803, {"msg": 1})
        self.assertEqual(dec_sh[36803][0]["challenge_num"], 5)

        _, dec_buy = self._call(16804, {"count": 2})
        self.assertEqual(dec_buy[36804][0]["challenge_num"], 7)
        self.assertEqual(dec_buy[36804][0]["buy_num"], 2)

        _, dec_match = self._call(16805, {"msg": 1})
        self.assertTrue(len(dec_match[36805][0]["infos"]) >= 1)

        _, dec_fight = self._call(16806, {"player_id": "100002"})
        self.assertIn(50001, dec_fight)
        self.assertTrue(str(dec_fight[50001][0]["id"]).startswith("468"))
        self.assertIn(36803, dec_fight)

        _, dec_rec = self._call(16807, {"msg": 1})
        self.assertEqual(dec_rec[36807][0]["success"], 1)
        self.assertTrue(len(dec_rec[36807][0]["infos"]) >= 1)
        vid = dec_rec[36807][0]["infos"][-1]["video_id"]

        _, dec_vid = self._call(16823, {"video_id": vid})
        self.assertIn(50001, dec_vid)

        _, dec_task = self._call(16808, {"type": 2, "task_id": "t_1"})
        self.assertIn(50006, dec_task)
        _, dec_shop = self._call(16809, {"msg": 2, "shop_id": "s_1", "count": 2})
        self.assertEqual(dec_shop[36809][0]["success"], 1)
        self.assertIn(50006, dec_shop)

        _, dec_race = self._call(16811, {"msg": 1})
        self.assertTrue(len(dec_race[36811][0]["groups"]) >= 1)
        _, dec_hy = self._call(16812, {"msg": 1})
        self.assertLessEqual(dec_hy[36812][0]["rank"], 50)
        _, dec_comp = self._call(16813, {"msg": 1})
        self.assertEqual(dec_comp[36813][0]["hasmsg"], 1)

        _, dec_zan = self._call(16814, {"player_id": "100002", "type": 1})
        self.assertIn(50006, dec_zan)
        _, dec_mg = self._call(16815, {"msg": 1})
        self.assertEqual(dec_mg[36815][0]["hasmes"], 1)
        _, dec_tz = self._call(16816, {"playerid": "100002", "num": 3})
        self.assertEqual(dec_tz[36816][0]["suc"], 1)
        self.assertEqual(dec_tz[36816][0]["itemnum"], 7)

        _, dec_rb = self._call(16819, {"type": 1})
        self.assertEqual(dec_rb[36819][0]["num"], 1)
        self.assertIn(50006, dec_rb)
        _, dec_rbrec = self._call(16820, {"msg": 1})
        self.assertEqual(dec_rbrec[36820][0]["success"], 1)
        _, dec_myjl = self._call(16821, {"typenum": 1})
        self.assertTrue(len(dec_myjl[36821][0]["jimes"]) >= 1)
        _, dec_gj = self._call(16822, {"type": 1, "rank": 1, "uid": "10001"})
        self.assertTrue(len(dec_gj[36822][0]["all_guess"]) >= 1)

        st = player_state.load_player(self.uid)
        self.assertEqual(st["tournament"]["buys"], 2)
        self.assertIn("t_1", st["tournament"]["tasks_claimed"])
        self.assertEqual(st["tournament"]["shop_bought"].get("s_1"), 2)
        self.assertIn("100002", st["tournament"]["zans"])

    def test_10_polish_shop1034_boxes_ordering_and_tiangong(self) -> None:
        # 1. All 12 shop_page tabs + 9001 black market present in 11401 (both "" and "9001")
        expected_shop_page = [
            "1010", "1021", "1031", "1032", "1033", "1034",
            "2001", "3001", "5001", "6001", "7001", "8001", "9001",
        ]
        for qsid in ("", "9001"):
            _, dec_all = self._call(11401, {"msg": 1, "shop_id": qsid})
            sids = {sd["shopid"] for sd in dec_all[31401][0]["shopdatas"]}
            for sid in expected_shop_page:
                self.assertIn(sid, sids)
            sd_1034 = next(sd for sd in dec_all[31401][0]["shopdatas"] if sd["shopid"] == "1034")
            self.assertEqual(len(sd_1034["items"]), 58)
            self.assertEqual(sd_1034["freeresetnum"], 1)

        # Grant star coins (200000014), buy 1034001 -> rem=0 & sync before 31402; then refresh 1034
        player_state.mutate_player(self.uid, lambda st: player_state.modify_currency(st, 200000014, 20000))
        pkts_buy, dec_buy1034 = self._call(11402, {"id": 1034001, "num": 1, "istips": 0, "type": 1})
        self.assertEqual(dec_buy1034[31402][0]["success"], 1)
        self.assertEqual(dec_buy1034[31402][0]["num"], 0)  # remaining stock after buying 1 of limit=1
        msg_seq_buy = [mid for _k, mid, _b in pkts_buy]
        self.assertLess(msg_seq_buy.index(50006), msg_seq_buy.index(31402))
        self.assertLess(msg_seq_buy.index(50003), msg_seq_buy.index(31402))

        pkts_rst, dec_rst1034 = self._call(11403, {"shopid": "1034", "typenum": 0})
        self.assertEqual(dec_rst1034[31403][0]["shopdata"]["shopid"], "1034")
        item_reset = next(it for it in dec_rst1034[31403][0]["shopdata"]["items"] if it["id"] == 1034001)
        self.assertEqual(item_reset["num"], 1)
        msg_seq_rst = [mid for _k, mid, _b in pkts_rst]
        self.assertLess(msg_seq_rst.index(50002), msg_seq_rst.index(31403))

        _, dec_act_9001 = self._call(11405, {"shop_id": "9001"})
        self.assertEqual(dec_act_9001[31405][0]["shop_data"]["shopid"], "9001")

        # 2. Boxes: 战备物资箱(202000008), 高级观星礼盒(202000006), 图腾碎片礼盒(202000002) & sync-first order
        def _seed_boxes(st: dict) -> None:
            player_state.add_item(st, 202000008, count=1)
            player_state.add_item(st, 202000006, count=1)
            player_state.add_item(st, 202000002, count=1)
            player_state.modify_currency(st, 200000002, 200000)

        player_state.mutate_player(self.uid, _seed_boxes)
        for box_cid, valid_cids in (
            (202000008, {201100001, 201200001, 201300002}),
            (202000006, {205000517, 205000506, 205000500}),
        ):
            pkts_u, dec_u = self._call(11509, {"cid": box_cid, "count": 1, "ext": "1"})
            self.assertEqual(dec_u[31509][0]["success"], 1)
            aw_cids = {int(a["key"]) for a in dec_u[50006][0]["cid_list"]}
            self.assertTrue(aw_cids & valid_cids, f"Box {box_cid} granted unexpected {aw_cids}")
            seq_u = [mid for _k, mid, _b in pkts_u]
            self.assertLess(seq_u.index(50006), seq_u.index(31509))
            self.assertLess(seq_u.index(50003), seq_u.index(31509))

        pkts_totem, dec_totem = self._call(11509, {"cid": 202000002, "count": 1, "ext": "1"})
        self.assertEqual(dec_totem[31509][0]["success"], 1)
        self.assertIn(50006, dec_totem)
        self.assertLess([m for _, m, _ in pkts_totem].index(50006), [m for _, m, _ in pkts_totem].index(31509))

        # 3. TianGong (synth_handlers 10701 / 10712 / 10713) sync-first & real execution
        def _seed_tiangong(st: dict) -> None:
            player_state.add_partner(st, 12010103, level=1, star=0)
            for _ in range(3):
                player_state.add_item(st, 210011101, count=1, item_type=3)

        player_state.mutate_player(self.uid, _seed_tiangong)
        _, dec_tuns_pre = self._call(10712, {"type": 1})
        self.assertTrue(len(dec_tuns_pre[30712][0]["cost_list"]) > 0)
        pkts_tuns, dec_tuns_exec = self._call(10712, {"type": 2})
        self.assertIn(50006, dec_tuns_exec)
        seq_tuns = [m for _, m, _ in pkts_tuns]
        self.assertLess(seq_tuns.index(50006), seq_tuns.index(30712))

        _, dec_art_pre = self._call(10713, {"state": 1, "type": 0, "quality": 0})
        self.assertGreaterEqual(len(dec_art_pre[30713][0]["equips"]), 3)
        pkts_art, dec_art_exec = self._call(10713, {"state": 2, "type": 0, "quality": 0})
        self.assertGreaterEqual(len(dec_art_exec[30713][0]["equips"]), 1)
        self.assertIn(50006, dec_art_exec)
        seq_art = [m for _, m, _ in pkts_art]
        self.assertLess(seq_art.index(50006), seq_art.index(30713))
        self.assertLess(seq_art.index(50003), seq_art.index(31509) if 31509 in seq_art else seq_art.index(30713))

    def test_11_round9_economy_full_audit(self) -> None:
        # 1. 18813 Req_FeiSheng_Intro read-only zero-write (Wave 24)
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("18813 must not write disk!")):
            _, dec_fs1 = self._call(18813, {"msg": 1})
            self.assertEqual(len(dec_fs1[38813][0]["desc"]), 2)
            self.assertIn("第 1 次查看", dec_fs1[38813][0]["desc"][0]["value"])
            self.assertIn("msg=1", dec_fs1[38813][0]["desc"][1]["value"])
            _, dec_fs2 = self._call(18813, {"msg": 2})
            self.assertEqual(len(dec_fs2[38813][0]["desc"]), 2)
            self.assertIn("第 1 次查看", dec_fs2[38813][0]["desc"][0]["value"])
            self.assertIn("msg=2", dec_fs2[38813][0]["desc"][1]["value"])

        # 2. Bag 5 tabs + batch shard synth + ut=12/13/3 boxes + split with cuid="0"
        split_uid_holder: dict[str, str] = {}

        def _seed_bag_and_recruit(st: dict) -> None:
            player_state.add_item(st, 205010103, count=40, item_type=5)
            player_state.add_item(st, 205010101, count=10, item_type=5)
            player_state.add_item(st, 202000106, count=1, item_type=2)
            player_state.add_item(st, 202000047, count=1, item_type=2)
            player_state.add_item(st, 202060009, count=1, item_type=2)
            fb_item = player_state.add_item(st, 210011101, count=1, item_type=3)
            fb_item["cuid"] = "0"
            split_uid_holder["fb_uid"] = str(fb_item["uid"])
            player_state.modify_currency(st, 200000003, 50000)
            player_state.modify_currency(st, 200000005, 5000)
            player_state.add_item(st, 203000001, count=20, item_type=3)
            player_state.add_item(st, 203000002, count=20, item_type=3)
            st.setdefault("recruit", {})["points"] = 5000

        player_state.mutate_player(self.uid, _seed_bag_and_recruit)
        for btype in (0, 1, 2, 3, 4, 6, 9, 99):
            _, dec_b = self._call(10101, {"type": btype})
            self.assertIn(50003, dec_b)

        pkts_batch, dec_batch = self._call(
            11509,
            {"cid": 205010103, "count": 1, "ext": "1", "value": "1", "cid_list": "205010103#2_205010101#1"},
        )
        self.assertEqual(dec_batch[31509][0]["success"], 1)
        seq_b = [m for _, m, _ in pkts_batch]
        self.assertLess(seq_b.index(50006), seq_b.index(31509))
        awards_b = {kv["key"]: int(kv["value"]) for kv in dec_batch[50006][0]["cid_list"]}
        self.assertEqual(awards_b.get("12010103"), 2)
        self.assertEqual(awards_b.get("12010101"), 1)

        _, dec_sel = self._call(11509, {"cid": 202000106, "count": 1, "ext": "1", "value": "1"})
        self.assertEqual(dec_sel[31509][0]["success"], 1)
        self.assertEqual(dec_sel[50006][0]["cid_list"][0]["key"], "12050205")

        _, dec_red = self._call(11509, {"cid": 202000047, "count": 1, "ext": "1", "value": "1"})
        self.assertEqual(dec_red[31509][0]["success"], 1)
        self.assertTrue(len(dec_red[50006][0]["cid_list"]) >= 2)

        _, dec_fb = self._call(11509, {"cid": 202060009, "count": 1, "ext": "1", "value": "1"})
        self.assertEqual(dec_fb[31509][0]["success"], 1)
        self.assertEqual(dec_fb[50006][0]["cid_list"][0]["key"], "210012201")

        _, dec_split = self._call(11575, {"type": 1, "cid_list": [split_uid_holder["fb_uid"]]})
        self.assertIn(50006, dec_split)

        # 3. Market 12 shop_page tabs + Black Market 5 tabs (9001, 9002, 9008, 9010, 9011) + 11403 refresh
        _, dec_all_shops = self._call(11401, {"shop_id": ""})
        returned_sids = {sd["shopid"] for sd in dec_all_shops[31401][0]["shopdatas"]}
        for sid in ("1010", "1021", "1031", "1032", "1033", "1034", "2001", "3001", "5001", "6001", "7001", "8001", "9001", "9002"):
            self.assertIn(sid, returned_sids)
        for sid in ("1010", "1021", "1031", "1032", "1033", "1034", "2001", "3001", "5001", "6001", "7001", "8001", "9001", "9002", "9008", "9010", "9011"):
            _, dec_one = self._call(11401, {"shop_id": sid})
            one_sids = {sd["shopid"] for sd in dec_one[31401][0]["shopdatas"]}
            self.assertIn(sid, one_sids)
            _, dec_act = self._call(11405, {"shop_id": sid})
            self.assertEqual(dec_act[31405][0]["shop_data"]["shopid"], sid)

        _, dec_upd = self._call(11403, {"shopid": "9001", "typenum": 1})
        self.assertEqual(dec_upd[31403][0]["shopdata"]["shopid"], "9001")
        self.assertEqual(dec_upd[31403][0]["shopdata"]["freeresetnum"], 4)

        # Quick-buy fallback shop entry 1010014 (203000002 egg x2 for 440 jade)
        jade_before = int((player_state.load_player(self.uid).get("currencies") or {}).get("200000003", 0))
        pkts_qb, dec_qb = self._call(11402, {"id": 1010014, "num": 2, "type": 0})
        self.assertEqual(dec_qb[31402][0]["success"], 1)
        self.assertEqual(dec_qb[31402][0]["id"], 1010014)
        self.assertIn(50006, dec_qb)
        seq_qb = [m for _, m, _ in pkts_qb]
        self.assertLess(seq_qb.index(50006), seq_qb.index(31402))
        jade_after = int((player_state.load_player(self.uid).get("currencies") or {}).get("200000003", 0))
        self.assertEqual(jade_after, jade_before - 440)

        # 4. Recruit pools 1/2/3/4 (1 & 10), wish list 11121, 10606
        _, dec_wish = self._call(11121, {"cid_list": "12010205_12020705_12030705", "act_id": 0})
        self.assertEqual(dec_wish[31121][0]["cid_list"], "12010205_12020705_12030705")
        _, dec_rinfo = self._call(10601, {"msg": 1, "act_id": 0})
        self.assertEqual(dec_rinfo[30601][0]["cid_list"], "12010205,12020705,12030705")

        for ptype in (1, 2, 3):
            for num in (1, 10):
                pkts_r, dec_r = self._call(10602, {"type": ptype, "num": num})
                self.assertEqual(len(dec_r[30602][0]["result_list"]), num)
                seq_r = [m for _, m, _ in pkts_r]
                self.assertIn(50006, dec_r)
                self.assertLess(seq_r.index(50004), seq_r.index(30602))

        pts_before_p4 = int(player_state.load_player(self.uid)["recruit"]["points"])
        pkts_p4, dec_p4 = self._call(10602, {"type": 4, "num": 1})
        self.assertEqual(len(dec_p4[30602][0]["result_list"]), 1)
        self.assertEqual(dec_p4[30602][0]["point"], pts_before_p4 - 1000)
        seq_p4 = [m for _, m, _ in pkts_p4]
        self.assertLess(seq_p4.index(50004), seq_p4.index(30602))

        _, dec_tip = self._call(10606, {"msg": 1})
        self.assertIn(30606, dec_tip)

    def test_12_round10_c2s_params_act_partner_and_shop_limits(self) -> None:
        def _seed_r10(st: dict) -> None:
            st.setdefault("currencies", {})["200000002"] = 5_000_000
            st["currencies"]["200000003"] = 20_000
            for _ in range(3):
                player_state.add_item(st, 206112100, count=1, item_type=2)  # category=1
                player_state.add_item(st, 206122100, count=1, item_type=2)  # category=2
            # Equipped copies must never be consumed by 10702
            for _ in range(3):
                eq_used = player_state.add_item(st, 206112100, count=1, item_type=2)
                eq_used["cuid"] = "p_1001"
            player_state.add_partner(st, 12010212, level=60, star=5)

        player_state.mutate_player(self.uid, _seed_r10)

        # 1. 10702 global red-dot preview (type=3, pz_list=1, show=1) keeps all categories visible
        _, dec_red = self._call(10702, {"type": 3, "pz_list": 1, "show": 1})
        red_map = {kv["key"]: int(kv["value"]) for kv in dec_red[30702][0]["equips"]}
        self.assertEqual(red_map.get("206112100"), 1)
        self.assertEqual(red_map.get("206122100"), 1)

        # Category-filtered preview (type=2, pz_list=1, show=1) returns only category=1 target
        _, dec_pre = self._call(10702, {"type": 2, "pz_list": 1, "show": 1})
        pre_map = {kv["key"]: int(kv["value"]) for kv in dec_pre[30702][0]["equips"]}
        self.assertEqual(pre_map, {"206112200": 1})

        # Category-filtered execution with omitted show (client reqHechengTimes(2, i.equip)) crafts 206112200
        pkts_exec1, dec_exec1 = self._call(10702, {"type": 2, "pz_list": 1})
        exec1_map = {kv["key"]: int(kv["value"]) for kv in dec_exec1[30702][0]["equips"]}
        self.assertEqual(exec1_map, {"206112200": 1})
        seq_e1 = [m for _, m, _ in pkts_exec1]
        self.assertIn(50006, dec_exec1)
        self.assertIn(50003, dec_exec1)
        self.assertLess(seq_e1.index(50006), seq_e1.index(30702))
        st_after_e1 = player_state.load_player(self.uid)
        unequipped_cat2 = [
            it for it in st_after_e1["bag"] if int(it.get("cid", 0)) == 206122100 and str(it.get("cuid", "") or "") in ("", "0")
        ]
        equipped_cat1 = [
            it for it in st_after_e1["bag"] if int(it.get("cid", 0)) == 206112100 and str(it.get("cuid", "") or "") == "p_1001"
        ]
        self.assertEqual(len(unequipped_cat2), 3)
        self.assertEqual(len(equipped_cat1), 3)

        # Execute category=2 via type=3, pz_list=2, show=2
        pkts_exec2, dec_exec2 = self._call(10702, {"type": 3, "pz_list": 2, "show": 2})
        self.assertEqual({kv["key"]: int(kv["value"]) for kv in dec_exec2[30702][0]["equips"]}, {"206122200": 1})
        self.assertLess([m for _, m, _ in pkts_exec2].index(50006), [m for _, m, _ in pkts_exec2].index(30702))

        # No craftable equips -> uses=[] and equips=[] (never emit dummy cid="1" or hecheng_times keys)
        _, dec_empty_pre = self._call(10702, {"type": 2, "pz_list": 3, "show": 1})
        self.assertEqual(dec_empty_pre[30702][0]["equips"], [])
        self.assertEqual(dec_empty_pre[30702][0]["uses"], [])
        _, dec_empty_exec = self._call(10702, {"type": 2, "pz_list": 3, "show": 0})
        self.assertEqual(dec_empty_exec[30702][0]["equips"], [])
        self.assertEqual(dec_empty_exec[30702][0]["uses"], [])

        # 2. 18807 / 18808 type-isolated daily fly award
        _, dec_fget = self._call(18808, {"type": 2, "key": "2"})
        self.assertIn("2#2#1", dec_fget[38807][0]["infos"])
        _, dec_ft2 = self._call(18807, {"type": 2})
        self.assertIn("2#2#1", dec_ft2[38807][0]["infos"])
        _, dec_ft1 = self._call(18807, {"type": 1})
        self.assertIn("2#1#0", dec_ft1[38807][0]["infos"])

        # 3. 18814 & 18815 type differentiation
        _, dec_r1 = self._call(18814, {"type": 1})
        _, dec_r2 = self._call(18814, {"type": 2})
        self.assertGreater(dec_r1[38814][0]["rank"], 0)
        self.assertNotEqual(dec_r1[38814][0]["infos"], dec_r2[38814][0]["infos"])

        _, dec_p0 = self._call(18815, {"type": 0})
        _, dec_p2 = self._call(18815, {"type": 2})
        self.assertEqual(dec_p0[38815][0]["type"], 0)
        self.assertEqual(dec_p2[38815][0]["type"], 1)
        self.assertEqual(len(dec_p2[38815][0]["power"]), 4)

        # 4. 11132 vo_list[].infos populated with real attributes (1001..1004)
        _, dec_ap = self._call(11132, {"act_id": 1001, "params": "1"})
        vo0 = dec_ap[31132][0]["vo_list"][0]
        attr_keys = {kv["key"]: int(kv["value"]) for kv in vo0["infos"]}
        for k in ("1001", "1002", "1003", "1004"):
            self.assertIn(k, attr_keys)
            self.assertGreater(attr_keys[k], 0)

        # 5. Shop purchase limit boundary (1010008 limit=1)
        _, dec_ok = self._call(11402, {"id": 1010008, "num": 1, "type": 0})
        self.assertEqual(dec_ok[31402][0]["success"], 1)
        self.assertEqual(dec_ok[31402][0]["num"], 0)
        jade_at_limit = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_over = self._call(11402, {"id": 1010008, "num": 1, "type": 0})
        self.assertEqual(dec_over[31402][0]["success"], 0)
        self.assertEqual(dec_over[31402][0]["num"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_at_limit)
        _, dec_s1010 = self._call(11401, {"shop_id": "1010"})
        s1010_items = {it["id"]: it["num"] for sd in dec_s1010[31401][0]["shopdatas"] if sd["shopid"] == "1010" for it in sd["items"]}
        self.assertEqual(s1010_items.get(1010008), 0)

    def test_13_round11_tiangong_3in1_and_economy_boundary_guards(self) -> None:
        # 1. TianGong 3-in-1 (10701 / 10702) insufficient/equipped/currency boundary guards
        seeded_uids: dict[str, list[str]] = {}

        def _seed_guards(st: dict) -> None:
            st.setdefault("currencies", {})["200000002"] = 100  # below 500 cost for 2_11
            st["currencies"]["200000003"] = 0
            u1 = str(player_state.add_item(st, 206112100, count=1, item_type=2)["uid"])
            u2 = str(player_state.add_item(st, 206112100, count=1, item_type=2)["uid"])
            eq_item = player_state.add_item(st, 206112100, count=1, item_type=2)
            eq_item["cuid"] = "p_1001"
            u_eq = str(eq_item["uid"])
            seeded_uids["two"] = [u1, u2]
            seeded_uids["eq"] = [u_eq]
            player_state.add_item(st, 205010103, count=10, item_type=5)  # < 20 needed for 3* synth

        player_state.mutate_player(self.uid, _seed_guards)

        # Only 2 unequipped + 1 equipped => preview must return empty, 10701(type=2) must reject
        _, dec_pre0 = self._call(10702, {"type": 2, "pz_list": 1, "show": 1})
        self.assertEqual(dec_pre0[30702][0]["equips"], [])
        self.assertEqual(dec_pre0[30702][0]["uses"], [])

        _, dec_2only = self._call(10701, {"type": 2, "uid_list": seeded_uids["two"], "impress": ""})
        self.assertEqual(dec_2only[30701][0]["cid_list"], [])
        _, dec_witheq = self._call(
            10701,
            {"type": 2, "uid_list": seeded_uids["two"] + seeded_uids["eq"], "impress": ""},
        )
        self.assertEqual(dec_witheq[30701][0]["cid_list"], [])

        # Add 3rd unequipped copy while 200000002 is still 100 (< 500): must reject without consuming equips/stones
        def _add_third(st: dict) -> None:
            seeded_uids["three"] = seeded_uids["two"] + [
                str(player_state.add_item(st, 206112100, count=1, item_type=2)["uid"])
            ]

        player_state.mutate_player(self.uid, _add_third)
        _, dec_nocost = self._call(10701, {"type": 2, "uid_list": seeded_uids["three"], "impress": ""})
        self.assertEqual(dec_nocost[30701][0]["cid_list"], [])
        st_chk = player_state.load_player(self.uid)
        self.assertEqual(int(st_chk["currencies"]["200000002"]), 100)
        self.assertEqual(
            len([it for it in st_chk["bag"] if int(it.get("cid", 0)) == 206112100]),
            4,
        )

        # Grant 5000 stones => 10702 preview & 10701 execution succeed cleanly
        player_state.mutate_player(self.uid, lambda st: player_state.modify_currency(st, 200000002, 5000))
        _, dec_pre1 = self._call(10702, {"type": 2, "pz_list": 1, "show": 1})
        self.assertEqual({kv["key"]: int(kv["value"]) for kv in dec_pre1[30702][0]["equips"]}, {"206112200": 1})
        self.assertEqual({kv["key"]: int(kv["value"]) for kv in dec_pre1[30702][0]["uses"]}, {"200000002": 500})

        pkts_ok, dec_ok = self._call(10701, {"type": 2, "uid_list": seeded_uids["three"], "impress": ""})
        self.assertEqual(dec_ok[30701][0]["cid_list"][0]["key"], "206112200")
        self.assertLess([m for _, m, _ in pkts_ok].index(50006), [m for _, m, _ in pkts_ok].index(30701))
        st_after = player_state.load_player(self.uid)
        self.assertEqual(int(st_after["currencies"]["200000002"]), 4600)
        self.assertEqual(
            [str(it.get("cuid", "")) for it in st_after["bag"] if int(it.get("cid", 0)) == 206112100],
            ["p_1001"],
        )

        # 2. Dianjin (11202) insufficient jade & VIP tequan (11006) no double-claim guards
        _, dec_dj_fail = self._call(11202, {"uid": "2"})
        self.assertEqual(int(dec_dj_fail[31202][0]["info"]["value"]), 10)
        self.assertNotIn(50006, dec_dj_fail)

        _, dec_tq1 = self._call(11006, {"key": "1"})
        self.assertEqual(dec_tq1[31006][0]["success"], 1)
        stones_after_tq1 = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        _, dec_tq2 = self._call(11006, {"key": "1"})
        self.assertEqual(dec_tq2[31006][0]["success"], 0)
        self.assertNotIn(50006, dec_tq2)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), stones_after_tq1)

        # 3. Shop (11402), Shard batch synth (11509), Recruit (10602) insufficient/zero-count guards
        _, dec_shop_zero = self._call(11402, {"id": 1010008, "num": 0, "type": 0})
        self.assertEqual(dec_shop_zero[31402][0]["success"], 0)
        _, dec_shop_nojade = self._call(11402, {"id": 1010008, "num": 1, "type": 0})
        self.assertEqual(dec_shop_nojade[31402][0]["success"], 0)

        _, dec_use_zero = self._call(11509, {"cid": 205010103, "count": 0, "ext": "1"})
        self.assertEqual(dec_use_zero[31509][0]["success"], 0)
        _, dec_use_short = self._call(11509, {"cid": 205010103, "count": 1, "ext": "1", "cid_list": "205010103#1_205010103#0"})
        self.assertEqual(dec_use_short[31509][0]["success"], 0)
        shards_left = next((int(it.get("count", 0)) for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == 205010103), 0)
        self.assertEqual(shards_left, 10)

        _, dec_rec_fail = self._call(10602, {"type": 1, "num": 10})
        self.assertEqual(dec_rec_fail[30602][0]["result_list"], [])

    def test_12_free_charge_tequan_dedup_and_libao_sync(self) -> None:
        """Verify 11002 avoids double-granting tequan packs, pushes 31005, and syncs libao/daily recharge."""
        # 1) Privilege pack recharge_id=120: props and tequan award overlap -> must NOT double-grant + must push 31005
        stones_before = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        pkts_120, dec_120 = self._call(11002, {"id": 120})
        self.assertEqual(dec_120[31002][0]["success"], 1)
        self.assertIn(31005, dec_120, "11002 buying tequan pack 120 must push 31005")
        st_after_120 = player_state.load_player(self.uid)
        self.assertEqual(
            int(st_after_120["currencies"]["200000002"]),
            stones_before + 100000,
            "11002 id=120 must grant 100000 stones once (no double grant)",
        )
        self.assertGreaterEqual(int(st_after_120["welfare"]["tequan_bought"].get("1", 0)), 1)

        # 2) Paid 2026 libao pack recharge_id=1070121 + libao_2 recharge_id=410: updates charge_bought, 31003 limits, and daily_progress.recharge
        pkts_107, dec_107 = self._call(11002, {"id": 1070121})
        self.assertEqual(dec_107[31002][0]["success"], 1)
        self.assertIn(31003, dec_107)
        limits_kv = {kv["key"]: kv["value"] for kv in dec_107[31003][0]["infos"]}
        self.assertIn("1#0", limits_kv.get("limits", ""))
        pkts_410, dec_410 = self._call(11002, {"id": 410})
        self.assertEqual(dec_410[31002][0]["success"], 1)
        self.assertIn(31003, dec_410)
        st_after_410 = player_state.load_player(self.uid)
        self.assertEqual(int(st_after_410["welfare"]["charge_bought"].get("1070121", 0)), 1)
        self.assertEqual(int(st_after_410["welfare"]["charge_bought"].get("410", 0)), 1)
        self.assertGreaterEqual(int(st_after_410["tasks"]["daily_progress"].get("recharge", 0)), 32)
        self.assertGreaterEqual(int(st_after_410["welfare"].get("total_recharge_rmb", 0)), 32)

    def test_13_paid_activity_state_machines_and_idempotency(self) -> None:
        """Verify all paid activity state machines (FirstCharge/DailyRecharge/GrowthFund/ShengLing/MonthCard/Welfare/LimitGift) and idempotency."""
        # 1) Super First Charge (9000002): locked -> 11002(1) unlocks tier 6 Day 1 (same-day 2nd locked), calendar rollovers unlock Days 2 & 3 -> 4th blocked
        _, d_fc0 = self._call(11102, {"id": 9000002})
        fc_kv0 = {kv["key"]: kv["value"] for kv in d_fc0[31102][0]["infos"]}
        self.assertIn("6", fc_kv0)
        self.assertTrue(fc_kv0["6"].startswith("1#0_"))
        _, d_fc_locked = self._call(11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_fc_locked[31103][0]["success"], 0)

        _, d_b1 = self._call(11002, {"id": 1})
        self.assertEqual(d_b1[31002][0]["success"], 1)
        self.assertTrue(any(p.get("id") == 9000002 for p in d_b1.get(31102, [])))
        _, d_fc_d1 = self._call(11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_fc_d1[31103][0]["success"], 1)
        _, d_fc_d1_dup = self._call(11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_fc_d1_dup[31103][0]["success"], 0)
        for day_tag in ("2000-01-01", "2000-01-02"):
            player_state.mutate_player(self.uid, lambda st, dt=day_tag: st.setdefault("welfare", {}).__setitem__("last_reset_day", dt))
            _, d_fc_ok = self._call(11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
            self.assertEqual(d_fc_ok[31103][0]["success"], 1)
        _, d_fc_dup = self._call(11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_fc_dup[31103][0]["success"], 0)

        # 2) Daily Recharge (9000003): free gift + idempotency + charge 317 -> claim tier 1 + idempotency
        _, d_dr_g1 = self._call(11103, {"id": 9000003, "infos": [{"key": "gift", "value": "1"}]})
        self.assertEqual(d_dr_g1[31103][0]["success"], 1)
        _, d_dr_g2 = self._call(11103, {"id": 9000003, "infos": [{"key": "gift", "value": "1"}]})
        self.assertEqual(d_dr_g2[31103][0]["success"], 0)
        _, d_b317 = self._call(11002, {"id": 317})
        self.assertEqual(d_b317[31002][0]["success"], 1)
        _, d_dr_t1 = self._call(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dr_t1[31103][0]["success"], 1)
        _, d_dr_t1_dup = self._call(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dr_t1_dup[31103][0]["success"], 0)

        # 3) Growth Fund (9900102, recharge_id=301): locked -> buy 301 -> dup 301 blocked -> claim lv10 -> dup lv10 & lv100 blocked
        _, d_gf_pre = self._call(11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_gf_pre[31103][0]["success"], 0)
        _, d_b301 = self._call(11002, {"id": 301})
        self.assertEqual(d_b301[31002][0]["success"], 1)
        _, d_b301_dup = self._call(11002, {"id": 301})
        self.assertEqual(d_b301_dup[31002][0]["success"], 0)
        _, d_gf10 = self._call(11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_gf10[31103][0]["success"], 1)
        _, d_gf10_dup = self._call(11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_gf10_dup[31103][0]["success"], 0)
        _, d_gf100 = self._call(11103, {"id": 9900102, "infos": [{"key": "get", "value": "100"}]})
        self.assertEqual(d_gf100[31103][0]["success"], 0)

        # 4) Honor Battle Pass / ShengLing (9000601, money_id=701): buy 701 unlocks & grants exp -> dup 701 blocked -> dual-track claim + idempotency
        _, d_b701 = self._call(11002, {"id": 701})
        self.assertEqual(d_b701[31002][0]["success"], 1)
        _, d_b701_dup = self._call(11002, {"id": 701})
        self.assertEqual(d_b701_dup[31002][0]["success"], 0)
        _, d_sl_info = self._call(11102, {"id": 9000601})
        sl_kv = {kv["key"]: kv["value"] for kv in d_sl_info[31102][0]["infos"]}
        self.assertEqual(sl_kv["lock"], "1")
        self.assertGreaterEqual(int(sl_kv["progress"]), 1000)
        _, d_sl_get = self._call(11103, {"id": 9000601, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_sl_get[31103][0]["success"], 1)
        _, d_sl_dup = self._call(11103, {"id": 9000601, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_sl_dup[31103][0]["success"], 0)

        # 5) Month Cards (9900103 / 9900104): auto-activated -> 50002 emits month_card/super_month_card -> daily claim + idempotency
        kv_role = dict(player_state.get_role_kv(player_state.load_player(self.uid)))
        self.assertEqual(kv_role["month_card"], 1)
        self.assertEqual(kv_role["super_month_card"], 1)
        for mcid in (9900103, 9900104):
            _, d_mc1 = self._call(11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc1[31103][0]["success"], 1)
            _, d_mc2 = self._call(11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc2[31103][0]["success"], 0)

        # 6) Weekly/Monthly Welfare (9900105 / 9900106) & LimitGift (11122/11123/9100701) & 11106 idempotency
        _, d_b304 = self._call(11002, {"id": 304})
        self.assertEqual(d_b304[31002][0]["success"], 1)
        _, d_w105 = self._call(11102, {"id": 9900105})
        self.assertIn("1#0#1", d_w105[31102][0]["infos"][0]["value"])
        _, d_b310 = self._call(11002, {"id": 310})
        self.assertEqual(d_b310[31002][0]["success"], 1)
        _, d_b310_dup = self._call(11002, {"id": 310})
        self.assertEqual(d_b310_dup[31002][0]["success"], 0)

        _, d_lg1 = self._call(11123, {"id": 9100701, "main_id": 900000, "params": "1"})
        self.assertGreater(len(d_lg1[31123][0]["infos"]), 0)
        self.assertGreater(d_lg1[31123][0]["left_time"], 0)
        _, d_blg = self._call(11002, {"id": 9100701})
        self.assertEqual(d_blg[31002][0]["success"], 1)
        _, d_blg_dup = self._call(11002, {"id": 9100701})
        self.assertEqual(d_blg_dup[31002][0]["success"], 0)

        p_pre = len(player_state.load_player(self.uid)["partners"])
        _, d_ten1 = self._call(11106, {"round": 1, "index": 1})
        p_mid = len(player_state.load_player(self.uid)["partners"])
        _, d_ten2 = self._call(11106, {"round": 1, "index": 1})
        p_end = len(player_state.load_player(self.uid)["partners"])
        self.assertEqual(p_mid, p_pre + 10)
        self.assertEqual(p_end, p_mid)
        self.assertEqual(d_ten2[31106][0]["result_list"], [])

    def test_14_round12_recruit_records_jinhua_vip_dianjin_and_special_uses(self) -> None:
        # 1. Recruit wish deduplication/validation, records persistence, num<=0 guard, 10604 team/lock guard, 11119 dedup
        def _seed_r12(st: dict) -> None:
            st.setdefault("currencies", {})["200000003"] = 50_000
            st.setdefault("role", {})["vip_level"] = 2
            player_state.add_item(st, 212000001, count=20, item_type=6)  # skin shard 1 (ut=10, need 20)
            player_state.add_item(st, 202000106, count=1, item_type=2)   # ut=12 self-select
            player_state.add_item(st, 201000002, count=5, item_type=3)   # convert test item
            player_state.add_item(st, 203000009, count=2, item_type=3)   # ut=5 affair item
            player_state.add_item(st, 201100001, count=1, item_type=5)   # ut=6 city shield item
            p_team = player_state.add_partner(st, 12010205, level=10, star=0)
            p_team["is_team"] = 1
            p_lock = player_state.add_partner(st, 12020705, level=10, star=0)
            p_lock["is_lock"] = 1
            st["_r12_puids"] = [str(p_team["uid"]), str(p_lock["uid"])]

        p_team_uid, p_lock_uid = player_state.mutate_player(self.uid, _seed_r12)["_r12_puids"]

        # 11121 deduplicates & preserves order; 10601 reflects cleaned wish_list
        self._call(11121, {"cid_list": "12010205_12010205_12020705", "act_id": 0})
        _, dec_rinfo = self._call(10601, {"msg": 1, "act_id": 0})
        self.assertEqual(dec_rinfo[30601][0]["cid_list"], "12010205,12020705")

        # 10602 num=0 guard & valid pull records persistence
        _, dec_zero_pull = self._call(10602, {"type": 1, "num": 0})
        self.assertEqual(dec_zero_pull[30602][0]["result_list"], [])
        _, dec_pull1 = self._call(10602, {"type": 1, "num": 1, "check": 1})
        self.assertEqual(len(dec_pull1[30602][0]["result_list"]), 1)
        rec_state = player_state.load_player(self.uid)["recruit"]
        self.assertEqual(rec_state.get("check_flag"), 1)
        self.assertGreaterEqual(len(rec_state.get("records") or []), 1)

        # 10604 refuses to delete teamed/locked sacrifice UIDs; 10605 partial & full reset
        self._call(10604, {"uid": p_team_uid, "point_id": 101, "uids": f"{p_lock_uid}#{p_team_uid}"})
        self._call(10604, {"uid": p_team_uid, "point_id": 102, "uids": ""})
        st_jh = player_state.load_player(self.uid)
        rem_puids = {str(p["uid"]) for p in st_jh["partners"]}
        self.assertIn(p_team_uid, rem_puids)
        self.assertIn(p_lock_uid, rem_puids)
        self._call(10605, {"uid": p_team_uid, "leve_num": 2})
        self.assertEqual(st_jh := player_state.load_player(self.uid)["partner_jinhua"][p_team_uid], ["101"])
        self._call(10605, {"uid": p_team_uid, "leve_num": 1})
        self.assertEqual(player_state.load_player(self.uid)["partner_jinhua"][p_team_uid], [])

        # 11119 double-claim guard
        _, dec_wf1 = self._call(11119, {"id": 1001})
        self.assertEqual(dec_wf1[31119][0]["success"], 1)
        jade_after_wf1 = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        _, dec_wf2 = self._call(11119, {"id": 1001})
        self.assertEqual(dec_wf2[31119][0]["success"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_after_wf1)

        # 2. Bag special use_type (ut=10 skin shard, ut=12 bounds, ext="3" convert, ut=5/6 consumables)
        _, dec_skin = self._call(11509, {"cid": 212000001, "count": 1, "ext": "1"})
        self.assertEqual(dec_skin[31509][0]["success"], 1)
        skins_map = player_state.load_player(self.uid).get("partner_skins", {})
        all_skins = {str(s) for lst in skins_map.values() if isinstance(lst, list) for s in lst}
        self.assertIn("1010504", all_skins)

        # Out-of-range self-select index or value="0" must fail without consuming 202000106
        _, dec_bad_idx = self._call(11509, {"cid": 202000106, "count": 999, "ext": "1", "value": "1"})
        self.assertEqual(dec_bad_idx[31509][0]["success"], 0)
        _, dec_bad_val = self._call(11509, {"cid": 202000106, "count": 0, "ext": "1", "value": "0"})
        self.assertEqual(dec_bad_val[31509][0]["success"], 0)
        self.assertEqual(dec_bad_val[31509][0]["left_count"], 1)

        # ext="3" ItemConvertView strict whitelist & rate (P1-8):
        # 1) Item without `convert` config must be rejected (even when target_cid is a valid item/currency)
        conv_before = sum(int(it.get("count", 0)) for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == 201000002)
        _, dec_conv_nocfg = self._call(11509, {"cid": 201000002, "count": 2, "ext": "3", "value": "201000003"})
        self.assertEqual(dec_conv_nocfg[31509][0]["success"], 0)
        self.assertEqual(dec_conv_nocfg[31509][0]["left_count"], conv_before)
        # 2) Item with `convert` & `convert_limit` validates target whitelist, min limit, and rate math
        prop_cfg = config_loader.get_table("propConfig")
        orig_row = dict(prop_cfg["201000002"])
        prop_cfg["201000002"]["convert"] = {"201000003": 2}
        prop_cfg["201000002"]["convert_limit"] = 2
        try:
            # Target not in convert map -> rejected
            _, dec_conv_bad = self._call(11509, {"cid": 201000002, "count": 2, "ext": "3", "value": "200000001"})
            self.assertEqual(dec_conv_bad[31509][0]["success"], 0)
            # Qty below convert_limit -> rejected
            _, dec_conv_low = self._call(11509, {"cid": 201000002, "count": 1, "ext": "3", "value": "201000003"})
            self.assertEqual(dec_conv_low[31509][0]["success"], 0)
            # Qty=5 with convert_limit=2, rate=2 -> consumes effective_qty=4, grants 4//2=2 of 201000003
            tgt_before = sum(int(it.get("count", 0)) for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == 201000003)
            _, dec_conv_ok = self._call(11509, {"cid": 201000002, "count": 5, "ext": "3", "value": "201000003"})
            self.assertEqual(dec_conv_ok[31509][0]["success"], 1)
            self.assertEqual(dec_conv_ok[31509][0]["left_count"], conv_before - 4)
            tgt_after = sum(int(it.get("count", 0)) for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == 201000003)
            self.assertEqual(tgt_after, tgt_before + 2)
        finally:
            prop_cfg["201000002"] = orig_row

        # P2-4: consume_item(cid=...) and split/fenjie by cid (11575/11525) strictly skip locked & equipped gear
        eq_cid = 230000001
        def _seed_locked_eq(st: dict) -> None:
            st["bag"] = [it for it in st.get("bag", []) if int(it.get("cid", 0)) != eq_cid]
            st["bag"].append({"uid": "eq_locked_1", "cid": eq_cid, "count": 1, "cuid": "", "is_lock": 1})
            st["bag"].append({"uid": "eq_worn_1", "cid": eq_cid, "count": 1, "cuid": "p_1001", "is_lock": 0})
            st["bag"].append({"uid": "eq_free_1", "cid": eq_cid, "count": 1, "cuid": "", "is_lock": 0})
        player_state.mutate_player(self.uid, _seed_locked_eq)
        # Splitting 2 by cid must fail because only 1 is unlocked & unequipped
        pkts_split_too_many, _ = self._call(11575, {"cid_list": [f"{eq_cid}#2"]})
        self.assertEqual(pkts_split_too_many, [])
        # Fenjie 2 by cid must also fail
        pkts_fj_too_many, _ = self._call(11525, {"cid": eq_cid, "item_num": 2})
        self.assertEqual(pkts_fj_too_many, [])
        # Splitting 1 by cid consumes ONLY eq_free_1; locked & equipped remain intact
        pkts_split_one, _ = self._call(11575, {"cid_list": [f"{eq_cid}#1"]})
        self.assertTrue(pkts_split_one)
        rem_uids = [it["uid"] for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == eq_cid]
        self.assertEqual(set(rem_uids), {"eq_locked_1", "eq_worn_1"})
        # Attempting 11525 or 11575 again must fail cleanly without touching locked or equipped gear
        self.assertEqual(self._call(11525, {"cid": eq_cid, "item_num": 1})[0], [])
        self.assertEqual(self._call(11575, {"cid_list": ["eq_locked_1", "eq_worn_1", f"{eq_cid}#1"]})[0], [])
        rem_uids_after = [it["uid"] for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == eq_cid]
        self.assertEqual(set(rem_uids_after), {"eq_locked_1", "eq_worn_1"})

        # ut=5 affair extra_count & ut=6 bag_buffs persistence
        _, dec_aff = self._call(11509, {"cid": 203000009, "count": 2, "ext": "1"})
        self.assertEqual(dec_aff[31509][0]["success"], 1)
        _, dec_buf = self._call(11509, {"cid": 201100001, "count": 1, "ext": "1"})
        self.assertEqual(dec_buf[31509][0]["success"], 1)
        st_u = player_state.load_player(self.uid)
        self.assertEqual(int((st_u.get("affair") or {}).get("extra_count", 0)), 2)
        self.assertEqual(int((st_u.get("bag_buffs") or {}).get("201100001", 0)), 1)

        # 3. Dianjin (11201/11202) free + jade order & VIP (11008) / daily gift (11004) guards
        _, dec_dj_info = self._call(11201, {"msg": 1})
        dj_rem_1 = int(next(kv["value"] for kv in dec_dj_info[31201][0]["dj_list"] if kv["key"] == "1"))
        self.assertGreater(dj_rem_1, 0)
        for step in range(dj_rem_1):
            _, dec_dj1 = self._call(11202, {"uid": "1"})
            self.assertEqual(int(dec_dj1[31202][0]["info"]["value"]), dj_rem_1 - 1 - step)
        _, dec_dj1_dup = self._call(11202, {"uid": "1"})
        self.assertEqual(int(dec_dj1_dup[31202][0]["info"]["value"]), 0)
        self.assertNotIn(50006, dec_dj1_dup)
        _, dec_dj2 = self._call(11202, {"uid": "2"})
        self.assertEqual(int(dec_dj2[31202][0]["info"]["value"]), 9)
        self.assertIn(50006, dec_dj2)

        _, dec_vip_hi = self._call(11008, {"vip_id": 5})  # vip_level=2 < 5 -> reject
        self.assertEqual(dec_vip_hi[31008][0]["success"], 0)
        _, dec_vip_ok = self._call(11008, {"vip_id": 1})
        self.assertEqual(dec_vip_ok[31008][0]["success"], 1)
        _, dec_vip_dup = self._call(11008, {"vip_id": 1})
        self.assertEqual(dec_vip_dup[31008][0]["success"], 0)

        _, dec_gift1 = self._call(11004, {"type": 1})
        self.assertEqual(dec_gift1[31004][0]["success"], 1)
        _, dec_gift2 = self._call(11004, {"type": 1})
        self.assertEqual(dec_gift2[31004][0]["success"], 0)

    def test_15_round13_shop_cross_day_reset_cards_theme_pity_and_tiangong_locks(self) -> None:
        # 1. Cross-day automatic reset for daily shop items & Black Market refresh counts (preserving limit_type=4)
        def _seed_r13(st: dict) -> None:
            st.setdefault("currencies", {})["200000003"] = 50_000
            st["currencies"]["200000023"] = 20_000
            st.setdefault("role", {})["vip_level"] = 2
            st.setdefault("recruit", {}).setdefault("theme_pity", {})["9012111"] = {
                "pity_5": 27,
                "pity_4": 0,
                "miss_up": 1,
            }
            p_src = player_state.add_partner(st, 12010205, level=10, star=0)
            p_locked3 = player_state.add_partner(st, 12010103, level=1, star=0)
            p_locked3["is_lock"] = 1
            p_team4 = player_state.add_partner(st, 12010404, level=1, star=0)
            p_team4["is_team"] = 1
            st["_r13_uids"] = [str(p_src["uid"]), str(p_locked3["uid"]), str(p_team4["uid"])]
            for _ in range(3):
                c_lock = player_state.add_item(st, 210011101, count=1, item_type=3)
                c_lock["is_lock"] = 1
            for _ in range(3):
                c_free = player_state.add_item(st, 210011101, count=1, item_type=3)
                c_free["cuid"] = "0"

        p_src_uid, p_locked_uid, p_team_uid = player_state.mutate_player(self.uid, _seed_r13)["_r13_uids"]

        self.assertEqual(self._call(11402, {"id": 1010008, "num": 1, "type": 0})[1][31402][0]["success"], 1)
        self.assertEqual(self._call(11402, {"id": 1020001, "num": 1, "type": 0})[1][31402][0]["success"], 1)
        _, dec_ref = self._call(11403, {"shopid": "9001", "typenum": 1})
        self.assertEqual(dec_ref[31403][0]["shopdata"]["freeresetnum"], 4)

        # Roll back last_reset_day -> simulate next day
        def _roll_day(st: dict) -> None:
            st.setdefault("shop", {})["last_reset_day"] = "2000-01-01"

        player_state.mutate_player(self.uid, _roll_day)
        _, dec_s1010 = self._call(11401, {"shop_id": "1010"})
        s1010 = {it["id"]: it["num"] for sd in dec_s1010[31401][0]["shopdatas"] if sd["shopid"] == "1010" for it in sd["items"]}
        self.assertEqual(s1010.get(1010008), 1)  # daily reset restored
        _, dec_s1021 = self._call(11401, {"shop_id": "1021"})
        s1021 = {it["id"]: it["num"] for sd in dec_s1021[31401][0]["shopdatas"] if sd["shopid"] == "1021" for it in sd["items"]}
        self.assertEqual(s1021.get(1020001), 0)  # permanent limit_type=4 preserved
        _, dec_9001 = self._call(11405, {"shop_id": "9001"})
        self.assertEqual(dec_9001[31405][0]["shop_data"]["freeresetnum"], 5)
        self.assertEqual(self._call(11402, {"id": 1010008, "num": 1, "type": 0})[1][31402][0]["success"], 1)

        # 2. Month card (11009), Tequan daily claim (11011), VIP realm (11012) activation & dedup
        _, dec_mc1 = self._call(11009, {"msg": 1})
        self.assertEqual(dec_mc1[31009][0]["success"], 1)
        _, dec_mc2 = self._call(11009, {"msg": 1})
        self.assertEqual(dec_mc2[31009][0]["success"], 0)

        self.assertEqual(self._call(11006, {"key": "1"})[1][31006][0]["success"], 1)
        _, dec_tqd1 = self._call(11011, {"msg": 1})
        self.assertEqual(dec_tqd1[31011][0]["success"], 1)
        self.assertIn(50006, dec_tqd1)
        _, dec_tqd2 = self._call(11011, {"msg": 1})
        self.assertEqual(dec_tqd2[31011][0]["success"], 0)

        _, dec_vr1 = self._call(11012, {"msg": 2, "realm": 1})
        self.assertIn(50006, dec_vr1)
        _, dec_vrd1 = self._call(11012, {"msg": 3})
        self.assertIn(50006, dec_vrd1)
        _, dec_vrd2 = self._call(11012, {"msg": 3})
        self.assertNotIn(50006, dec_vrd2)

        # 3. Theme recruit (9012111) wish-list pity counter & guaranteed UP pull
        self._call(11121, {"cid_list": "12011305_12010805_12011505", "act_id": 9012111})
        _, dec_ti = self._call(10601, {"msg": 1, "act_id": 9012111})
        self.assertEqual(dec_ti[30601][0]["need_num"], 1)
        _, dec_tp = self._call(10602, {"type": 9012111, "num": 1})
        picked_cid = dec_tp[30602][0]["result_list"][0]
        self.assertIn(picked_cid, (12011305, 12010805, 12011505))
        self.assertEqual(dec_tp[30602][0]["need_num"], 28)

        # 4. TianGong lock/team protection (10704, 10712, 10713)
        _, dec_chg_lock = self._call(10704, {"source": p_src_uid, "material": [p_locked_uid], "target": 12010805})
        self.assertEqual(dec_chg_lock[30704][0]["success"], 0)
        _, dec_chg_team = self._call(10704, {"source": p_src_uid, "material": [p_team_uid], "target": 12010805})
        self.assertEqual(dec_chg_team[30704][0]["success"], 0)

        self._call(10712, {"type": 2})
        rem_puids = {str(p["uid"]) for p in player_state.load_player(self.uid)["partners"]}
        self.assertIn(p_locked_uid, rem_puids)
        self.assertIn(p_team_uid, rem_puids)

        _, dec_art = self._call(10713, {"state": 2, "type": 0, "quality": 0})
        self.assertEqual(len(dec_art[30713][0]["equips"]), 1)
        locked_cars = [
            it for it in player_state.load_player(self.uid)["bag"]
            if int(it.get("cid", 0)) == 210011101 and int(it.get("is_lock", 0) or 0) == 1
        ]
        self.assertEqual(len(locked_cars), 3)

    def test_16_round14_timers_split_lock_and_exchange_guards(self) -> None:
        # 1. Shop & Black Market countdown audit (0 <= timers <= 604800, never Unix epoch)
        _, dec_all = self._call(11401, {"shop_id": ""})
        by_sid = {sd["shopid"]: sd for sd in dec_all[31401][0]["shopdatas"]}
        for sid, sd in by_sid.items():
            self.assertGreaterEqual(sd["timers"], 0, msg=f"negative timers on shop {sid}")
            self.assertLessEqual(sd["timers"], 604800, msg=f"epoch leaked into timers on shop {sid}")
        self.assertEqual(by_sid["9001"]["timers"], 7200)
        self.assertTrue(1 <= by_sid["1010"]["timers"] <= 86400)
        self.assertTrue(1 <= by_sid["1033"]["timers"] <= 604800)
        self.assertEqual(by_sid["1021"]["timers"], 0)

        # 2. Recruit countdowns (<= 86400s) & pool 4 insufficient points boundary
        _, dec_p1 = self._call(10602, {"type": 1, "num": 1})
        self.assertTrue(0 < dec_p1[30602][0]["last_time"] <= 86400)
        _, dec_ri = self._call(10601, {"msg": 1, "act_id": 0})
        for kv in dec_ri[30601][0]["time_list"]:
            self.assertTrue(0 <= int(kv["value"]) <= 86400)

        player_state.mutate_player(self.uid, lambda st: st.setdefault("recruit", {}).__setitem__("points", 999))
        p_cnt_before = len(player_state.load_player(self.uid)["partners"])
        _, dec_p4_fail = self._call(10602, {"type": 4, "num": 1})
        self.assertEqual(dec_p4_fail[30602][0]["result_list"], [])
        self.assertEqual(int(player_state.load_player(self.uid)["recruit"]["points"]), 999)
        self.assertEqual(len(player_state.load_player(self.uid)["partners"]), p_cnt_before)

        # 3. Bag split (11560 / 11575) lock, equipped & zero-count guards
        uids: dict[str, str] = {}

        def _seed_split(st: dict) -> None:
            it_lock = player_state.add_item(st, 210011101, count=1, item_type=3)
            it_lock["is_lock"] = 1
            it_eq = player_state.add_item(st, 210011101, count=1, item_type=3)
            it_eq["cuid"] = "p_1001"
            it_free = player_state.add_item(st, 210011101, count=1, item_type=3)
            it_free["cuid"] = "0"
            uids["lock"] = str(it_lock["uid"])
            uids["eq"] = str(it_eq["uid"])
            uids["free"] = str(it_free["uid"])

        player_state.mutate_player(self.uid, _seed_split)
        _, dec_split_bad = self._call(
            11575,
            {"type": 1, "cid_list": [uids["lock"], uids["eq"], f"{uids['free']}#0"]},
        )
        self.assertNotIn(50006, dec_split_bad)
        bag_uids = {str(it.get("uid", "")) for it in player_state.load_player(self.uid)["bag"]}
        self.assertIn(uids["lock"], bag_uids)
        self.assertIn(uids["eq"], bag_uids)
        self.assertIn(uids["free"], bag_uids)

        _, dec_split_ok = self._call(11560, {"type": 1, "uid_list": [uids["free"]]})
        self.assertIn(50006, dec_split_ok)
        bag_uids_after = {str(it.get("uid", "")) for it in player_state.load_player(self.uid)["bag"]}
        self.assertNotIn(uids["free"], bag_uids_after)
        self.assertIn(uids["lock"], bag_uids_after)
        self.assertIn(uids["eq"], bag_uids_after)

        # 4. Tournament 36802 / 36812 / 36815 curr_timer == server Unix time (no 20802-day drift)
        _, dec_t1 = self._call(16802, {"msg": 1})
        t1 = dec_t1[36802][0]
        self.assertEqual(t1["end_timer"] - t1["curr_timer"], 604800)
        self.assertGreater(t1["curr_timer"], 1_700_000_000)
        _, dec_t2 = self._call(16812, {"msg": 1})
        self.assertGreater(dec_t2[36812][0]["curr_timer"], 1_700_000_000)
        _, dec_t3 = self._call(16815, {"msg": 1})
        self.assertGreater(dec_t3[36815][0]["curr_timer"], 1_700_000_000)

    def test_17_round15_dedup_treasure_theme_and_shop_consistency(self) -> None:
        from handlers import synth_handlers

        # 1. Architecture dedup: synth_handlers delegates award granting to handlers.grant_awards
        self.assertFalse(hasattr(synth_handlers, "_grant_awards"))

        def _seed_r15(st: dict) -> None:
            p_sac = player_state.add_partner(st, 12010203, level=1, star=0)
            p_reb = player_state.add_partner(st, 12010404, level=15, star=1)
            st["_r15_uids"] = [str(p_sac["uid"]), str(p_reb["uid"])]

        sac_uid, reb_uid = player_state.mutate_player(self.uid, _seed_r15)["_r15_uids"]
        _, dec_sac = self._call(10701, {"type": 4, "uid_list": [sac_uid]})
        self.assertIn(50006, dec_sac)
        self.assertNotIn(sac_uid, {str(p["uid"]) for p in player_state.load_player(self.uid)["partners"]})
        _, dec_reb = self._call(10703, {"id": reb_uid, "type": 3})
        self.assertEqual(dec_reb[50022][0]["msg_id"], 10703)
        self.assertEqual(dec_reb[50022][0]["success"], 1)
        self.assertIn(50006, dec_reb)
        reb_after = next(p for p in player_state.load_player(self.uid)["partners"] if str(p["uid"]) == reb_uid)
        self.assertEqual(int(reb_after["level"]), 1)
        self.assertEqual(int(reb_after["star"]), 0)

        # 2. Treasure split (19305) rejects empty/nonexistent codes and grants exact count for real items
        stone_before = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        _, dec_sp_empty = self._call(19305, {"code_list": []})
        self.assertEqual(dec_sp_empty[39305][0]["success"], 0)
        self.assertNotIn(50006, dec_sp_empty)
        _, dec_sp_miss = self._call(19305, {"code_list": ["nonexistent_999"]})
        self.assertEqual(dec_sp_miss[39305][0]["success"], 0)
        self.assertNotIn(50006, dec_sp_miss)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), stone_before)

        self._call(19301, {"id": "1010101", "type": 1, "up_num": 1})
        stone_mid = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        _, dec_sp_ok = self._call(19305, {"code_list": ["1010101", "nonexistent_999"]})
        self.assertEqual(dec_sp_ok[39305][0]["success"], 1)
        self.assertIn(50006, dec_sp_ok)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), stone_mid + 2000)

        # 3. Shop auto-buy (11408) deduplicates & isolates shop_id
        _, dec_a2 = self._call(11408, {"shop_id": "1010", "type": 2, "info": "1010010_1010010_1020001_bad"})
        self.assertEqual(dec_a2[31408][0]["auto_info"], "1010010")
        _, dec_a3 = self._call(11408, {"shop_id": "1010", "type": 3})
        self.assertIn(50006, dec_a3)

        # 4. Theme summon wish isolation per act_id & integral points
        self._call(11121, {"cid_list": "12011305_12010805", "act_id": 9012111})
        self._call(11121, {"cid_list": "12010105", "act_id": 9012112})
        _, dec_ti_1 = self._call(10601, {"msg": 1, "act_id": 9012111})
        _, dec_ti_2 = self._call(10601, {"msg": 1, "act_id": 9012112})
        _, dec_ti_3 = self._call(10601, {"msg": 1, "act_id": 9012113})
        self.assertEqual(dec_ti_1[30601][0]["cid_list"], "12011305,12010805")
        self.assertEqual(dec_ti_2[30601][0]["cid_list"], "12010105")
        self.assertEqual(dec_ti_3[30601][0]["cid_list"], "")

        pts_before = int((player_state.load_player(self.uid).get("recruit") or {}).get("points", 0))
        _, dec_tp = self._call(10602, {"type": 9012111, "num": 1})
        self.assertEqual(len(dec_tp[30602][0]["result_list"]), 1)
        self.assertEqual(
            int((player_state.load_player(self.uid).get("recruit") or {}).get("points", 0)),
            pts_before + 20,
        )

        # 5. Full shop tab countdown & 11405 consistency check
        _, dec_all = self._call(11401, {"shop_id": ""})
        by_sid = {sd["shopid"]: sd for sd in dec_all[31401][0]["shopdatas"]}
        for sid in ("1010", "1034", "6001", "9001", "9002"):
            self.assertTrue(1 <= by_sid[sid]["timers"] <= 86400, msg=f"bad daily timer on {sid}")
        for sid in ("1033", "5001", "7001"):
            self.assertTrue(1 <= by_sid[sid]["timers"] <= 604800, msg=f"bad weekly timer on {sid}")
        for sid in ("1021", "1031", "1032", "2001", "3001", "8001"):
            self.assertEqual(by_sid[sid]["timers"], 0, msg=f"non-zero permanent timer on {sid}")
        for sid in ("1034", "6001", "7001", "9001"):
            _, dec_act = self._call(11405, {"shop_id": sid})
            self.assertEqual(dec_act[31405][0]["shop_data"]["timers"], by_sid[sid]["timers"])

        # 6. WanJie JiDou (16302) server_list & 3-segment skill_list format
        _, dec_wj = self._call(16302, {"msg": 1})
        wj_pkt = dec_wj[36302][0]
        for srv_tok in wj_pkt["server_list"].split("#"):
            self.assertTrue(srv_tok.isdigit(), msg=f"non-numeric server_list token: {srv_tok}")
        self.assertEqual(len(wj_pkt["skill_list"].split("#")), 3)
        self.assertTrue(wj_pkt["skill_list"].split("#")[2].isdigit())

    def test_18_round16_treasure_full_loop(self) -> None:
        # 1. 19302(type=0) panel query must NOT draw, grant awards, or mutate items
        stone_init = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        _, dec_q0 = self._call(19302, {"type": 0, "num": 1})
        self.assertEqual(dec_q0[39302][0]["type"], 0)
        self.assertEqual(dec_q0[39302][0]["result_list"], [])
        self.assertEqual(dec_q0[39302][0]["times"], 0)
        self.assertNotIn(50006, dec_q0)
        self.assertIn(39301, dec_q0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), stone_init)

        # 2. 19303 empty news returns ["msg": ""] guard (never breaks value.split("_"))
        _, dec_news0 = self._call(19303, {"type": 1})
        self.assertEqual(dec_news0[39303][0]["news"][0]["key"], "msg")

        # 3. Full loop 19302(draw) -> 19301(up/star + 50018) -> 19304(ratio 0..1) -> 19303 -> 19305(push 39301+50018)
        _, dec_draw = self._call(19302, {"type": 1, "num": 2})
        self.assertEqual(len(dec_draw[39302][0]["result_list"]), 2)
        self.assertIn(39301, dec_draw)

        _, dec_news1 = self._call(19303, {"type": 1})
        self.assertEqual(len(dec_news1[39303][0]["news"][0]["value"].split("_")), 3)

        def _seed_broken(st: dict) -> None:
            tr = st.setdefault("treasure_ext", {})
            tr.setdefault("broken", {})["207000001"] = 2

        player_state.mutate_player(self.uid, _seed_broken)
        _, dec_star = self._call(19301, {"id": "1010101", "type": 3, "up_num": 1})
        self.assertEqual(dec_star[39301][0]["data"][0]["cid"], "1010102")
        self.assertIn(50018, dec_star)

        _, dec_attr = self._call(19304, {"type": 1})
        ratio_val = float(dec_attr[39304][0]["num"])
        self.assertTrue(0.0 <= ratio_val <= 1.0, msg=f"bad 39304 ratio: {ratio_val}")

        # Invalid/empty split still guarded
        _, dec_bad_sp = self._call(19305, {"code_list": []})
        self.assertEqual(dec_bad_sp[39305][0]["success"], 0)
        self.assertNotIn(39301, dec_bad_sp)

        # Valid split on item + broken shard pushes 39301 + 50018
        _, dec_ok_sp = self._call(19305, {"code_list": ["1010101", "207000001"]})
        self.assertEqual(dec_ok_sp[39305][0]["success"], 1)
        self.assertIn(39301, dec_ok_sp)
        self.assertEqual(dec_ok_sp[39301][0]["data"], [])
        self.assertIn(50018, dec_ok_sp)
        self.assertEqual(dec_ok_sp[50018][0]["item"][0]["value"], 0)

    def test_19_round17_greek_and_gods_temple_audit(self) -> None:
        # 1. 17505 type=1 (6 underscore fields) & type=2 Finals (2 '#' pairs x 9 '_' fields)
        _, dec_p1 = self._call(17505, {"type": 1, "stage": 1})
        self.assertEqual(len(dec_p1[37505][0]["arr"]), 5)
        for kv in dec_p1[37505][0]["arr"]:
            parts = kv["value"].split("_")
            self.assertGreaterEqual(len(parts), 6, msg=f"bad 37505 type=1 item: {kv}")
            self.assertTrue(parts[2].isdigit())
            self.assertTrue(parts[5].isdigit())

        _, dec_p2 = self._call(17505, {"type": 2, "stage": 2})
        self.assertEqual(dec_p2[37505][0]["type"], 2)
        self.assertEqual(dec_p2[37505][0]["stage"], 2)
        for kv in dec_p2[37505][0]["arr"]:
            halves = kv["value"].split("#")
            self.assertEqual(len(halves), 2, msg=f"bad 37505 finals item: {kv}")
            for side in halves:
                cols = side.split("_")
                self.assertEqual(len(cols), 9, msg=f"bad finals side columns: {side}")
                self.assertTrue(cols[2].isdigit())
                self.assertIn(cols[7], ("0", "1"))

        # 2. 17503 real God equip upgrade/star/untie pushes 50003 & updates bag
        g_uids: list[str] = []

        def _seed_god_eq(st: dict) -> None:
            eq1 = player_state.add_item(st, 250010101, count=1, item_type=2)
            eq2 = player_state.add_item(st, 250010101, count=1, item_type=2)
            g_uids.extend([str(eq1["uid"]), str(eq2["uid"])])

        player_state.mutate_player(self.uid, _seed_god_eq)
        _, dec_up = self._call(17503, {"type": 1, "uid": g_uids[0], "num": 3})
        self.assertIn(50003, dec_up)
        _, dec_st = self._call(17503, {"type": 2, "uid": g_uids[0], "num": 1})
        self.assertIn(50003, dec_st)
        eq_now = next(it for it in player_state.load_player(self.uid)["bag"] if str(it.get("uid")) == g_uids[0])
        self.assertEqual(int(eq_now["level"]), 4)
        self.assertEqual(int(eq_now["star"]), 1)

        _, dec_un = self._call(17503, {"type": 3, "uid": "", "num": 0, "untie": [g_uids[1]]})
        self.assertIn(50006, dec_un)
        self.assertNotIn(g_uids[1], {str(it.get("uid")) for it in player_state.load_player(self.uid)["bag"]})

        # 3. 17507 pvp_fight <= 0 guard (zero fights, zero 50001/50006)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("greek_temple", {}).__setitem__("pvp_fight", 0))
        _, dec_no_fight = self._call(17507, {"id": 2})
        self.assertNotIn(50001, dec_no_fight)
        self.assertNotIn(50006, dec_no_fight)
        self.assertEqual(dec_no_fight[37504][0]["my_fight"], 0)

    def test_20_r3_period_resets_monthly_limits_and_longtail_acts(self) -> None:
        """Verify P1-1 cross-day/week/month resets, P1-2 9900106 tier4(313)x3 limit, and long-tail 9000201/9012001."""
        import datetime

        # 1) P1-2: Monthly Welfare 9900106 tier 7 (cid=1050118, ac.limit=3, rc.buy_time=6) -> 3 buys succeed, 4th blocked
        for expected_rem in (2, 1, 0):
            _, d_1050118 = self._call(11002, {"id": 1050118})
            self.assertEqual(d_1050118[31002][0]["success"], 1, f"1050118 buy should succeed (rem->{expected_rem})")
            _, d_106 = self._call(11102, {"id": 9900106})
            self.assertIn(f"7#{expected_rem}#1", d_106[31102][0]["infos"][0]["value"])
        _, d_1050118_4th = self._call(11002, {"id": 1050118})
        self.assertEqual(d_1050118_4th[31002][0]["success"], 0, "4th buy of 1050118 must be blocked")
        # P2-2: 11103 branch also respects max(bucket, charge_bought[rc_id]) and paid guard
        _, d_106_11103_dup = self._call(11103, {"id": 9900106, "infos": [{"key": "get", "value": "7"}]})
        self.assertEqual(d_106_11103_dup[31103][0]["success"], 0)

        # 2) P1-1: Dual Month Cards dynamic 30-day date range & cross-day reset + Daily Recharge (9000003/317) cross-day reset
        _, d_mc_info = self._call(11102, {"id": 9900103})
        mc_kv = {kv["key"]: kv["value"] for kv in d_mc_info[31102][0]["infos"]}
        today_str = datetime.date.today().strftime("%Y-%m-%d")
        self.assertTrue(mc_kv["day"].startswith(today_str + "#"), f"Expected dynamic start date {today_str}, got {mc_kv['day']}")

        for mcid in (9900103, 9900104):
            _, d_mc_day1 = self._call(11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc_day1[31103][0]["success"], 1)
            _, d_mc_day1_dup = self._call(11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc_day1_dup[31103][0]["success"], 0)

        _, d_317_d1 = self._call(11002, {"id": 317})
        self.assertEqual(d_317_d1[31002][0]["success"], 1)
        _, d_dr_g1 = self._call(11103, {"id": 9000003, "infos": [{"key": "gift", "value": "1"}]})
        self.assertEqual(d_dr_g1[31103][0]["success"], 1)
        _, d_dr_t1 = self._call(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dr_t1[31103][0]["success"], 1)

        # Buy Super Fund 9000201 (cid=302) & claim Day 1
        _, d_302 = self._call(11002, {"id": 302})
        self.assertEqual(d_302[31002][0]["success"], 1)
        _, d_sf_d1 = self._call(11103, {"id": 9000201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_sf_d1[31103][0]["success"], 1)
        _, d_sf_d1_dup = self._call(11103, {"id": 9000201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_sf_d1_dup[31103][0]["success"], 0)

        # Simulate rolling to next natural day
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"),
        )
        for mcid in (9900103, 9900104):
            _, d_mc_day2 = self._call(11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc_day2[31103][0]["success"], 1, f"MonthCard {mcid} must be claimable on Day 2")
        st_day2 = player_state.load_player(self.uid)
        self.assertEqual(st_day2["welfare"]["month_cards"]["9900103"]["claimed_days"], 2)
        self.assertEqual(st_day2["welfare"]["month_cards"]["9900104"]["claimed_days"], 2)

        _, d_dr_g2 = self._call(11103, {"id": 9000003, "infos": [{"key": "gift", "value": "1"}]})
        self.assertEqual(d_dr_g2[31103][0]["success"], 1, "Daily gift must reset on Day 2")
        _, d_317_d2 = self._call(11002, {"id": 317})
        self.assertEqual(d_317_d2[31002][0]["success"], 1, "Daily charge 317 must be re-buyable on Day 2")
        _, d_dr_t1_d2 = self._call(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dr_t1_d2[31103][0]["success"], 1, "Daily recharge tier 1 must be claimable on Day 2")
        _, d_sf_d2 = self._call(11103, {"id": 9000201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_sf_d2[31103][0]["success"], 1, "Super Fund 9000201 must be claimable on Day 2")

        # 3) Weekly (9900105) & Monthly (9900106) cross-period reset
        _, d_304 = self._call(11002, {"id": 304})
        self.assertEqual(d_304[31002][0]["success"], 1)
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("welfare", {}).update({"last_reset_week": "2020-W01", "last_reset_month": "2020-01"}),
        )
        _, d_105_rst = self._call(11102, {"id": 9900105})
        self.assertIn("1#1#1", d_105_rst[31102][0]["infos"][0]["value"])
        _, d_106_rst = self._call(11102, {"id": 9900106})
        self.assertIn("7#3#2", d_106_rst[31102][0]["infos"][0]["value"])
        _, d_1050118_next_mo = self._call(11002, {"id": 1050118})
        self.assertEqual(d_1050118_next_mo[31002][0]["success"], 1, "1050118 must be buyable again in new month")

        # 4) Long-tail cumulative recharge template (9012001): total_rmb >= 80 -> state key + idempotent claim
        _, d_9012 = self._call(11102, {"id": 9012001})
        self.assertEqual(d_9012[31102][0]["infos"][0]["key"], "state")
        self.assertTrue(d_9012[31102][0]["infos"][0]["value"].startswith("1#1#"))
        _, d_9012_get = self._call(11103, {"id": 9012001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_9012_get[31103][0]["success"], 1)
        _, d_9012_dup = self._call(11103, {"id": 9012001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_9012_dup[31103][0]["success"], 0)

    def test_21_r4_jitian_haoli_3000501_and_wx_share_bypass(self) -> None:
        """Verify 3000501 (积天豪礼) counts distinct qualifying recharge days (not RMB) and WX share activities bypass locally."""
        import config_loader
        from handlers import world_init_handlers

        ac = config_loader.get_table("activityConfig") or {}
        row_3000501 = ac.get("3000501") or {}
        self.assertFalse(world_init_handlers._is_cumulative_recharge_act(row_3000501))
        self.assertTrue(world_init_handlers._is_recharge_days_act(row_3000501))

        # Day 1: Recharge 128 RMB (cid=313) -> still only 1 qualifying day, so tier 1 passes & tier 2 is blocked!
        _, d_313 = self._call(11002, {"id": 313})
        self.assertEqual(d_313[31002][0]["success"], 1)
        _, d_3000501_i1 = self._call(11102, {"id": 3000501})
        st_str_1 = d_3000501_i1[31102][0]["infos"][0]["value"]
        self.assertIn("1#1#1", st_str_1)
        self.assertIn("2#0#1", st_str_1)
        _, d_t1_ok = self._call(11103, {"id": 3000501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_t1_ok[31103][0]["success"], 1)
        _, d_t1_dup = self._call(11103, {"id": 3000501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_t1_dup[31103][0]["success"], 0)
        _, d_t2_early = self._call(11103, {"id": 3000501, "infos": [{"key": "get", "value": "2"}]})
        self.assertEqual(d_t2_early[31103][0]["success"], 0, "Tier 2 must require 2 distinct recharge days, not 2 RMB")

        # Day 2 rollover: record previous day in recharge_days, recharge >=6 RMB today -> 2 qualifying days -> tier 2 claimable
        def _sim_day2(st: dict) -> None:
            wf = st.setdefault("welfare", {})
            wf["last_reset_day"] = "2020-01-01"
            wf["recharge_days"] = ["2020-01-01"]

        player_state.mutate_player(self.uid, _sim_day2)
        _, d_317_d2 = self._call(11002, {"id": 317})
        self.assertEqual(d_317_d2[31002][0]["success"], 1)
        _, d_t2_ok = self._call(11103, {"id": 3000501, "infos": [{"key": "get", "value": "2"}]})
        self.assertEqual(d_t2_ok[31103][0]["success"], 1)

        # WX share bypass activities 8900101 / 8900102 / 8900103
        for aid in (8900101, 8900102):
            _, d_info = self._call(11102, {"id": aid})
            self.assertEqual(d_info[31102][0]["infos"][0]["value"], "1")
            _, d_get1 = self._call(11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_get1[31103][0]["success"], 1)
            _, d_get2 = self._call(11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_get2[31103][0]["success"], 0)
        _, d_s3 = self._call(11103, {"id": 8900103, "infos": [{"key": "get", "value": "1#friend_a"}]})
        self.assertEqual(d_s3[31103][0]["success"], 1)
        _, d_s3_dup = self._call(11103, {"id": 8900103, "infos": [{"key": "get", "value": "1#friend_a"}]})
        self.assertEqual(d_s3_dup[31103][0]["success"], 0)

    def test_22_r5_anti_exploit_idempotency_and_daily_resets(self) -> None:
        """Verify R5 anti-exploit locks & cross-day resets for 10508/11150/11315/16309/16505/18204/18808."""
        import mock_ws
        import proto_schema

        def _call_any(mid: int, payload: dict) -> dict:
            raw = proto_schema.encode_by_id(mid, payload)
            out = mock_ws.HANDLERS[mid](self.sess, raw)
            dec: dict = {}
            for _, oid, obody in out:
                dec.setdefault(oid, []).append(proto_schema.decode_by_id(oid, obody))
            return dec

        # 1) 10508 Req_Send_Get strict state + speedup balance + idempotency guards
        jade0 = int(player_state.load_player(self.uid)["currencies"].get("200000003", 0))
        d_miss = _call_any(10508, {"task_id": "99999", "task_uid": "nonexistent"})
        self.assertNotIn(50006, d_miss)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"].get("200000003", 0)), jade0)

        # Unstarted task (state=-1, end_time=0) must be rejected and remain in dispatch_tasks
        r_info = _call_any(10506, {"msg": 1})
        t0_key = r_info[30506][0]["task_list"][0]["key"]
        t0_id, t0_uid = t0_key.split("_", 1)
        d_unstarted = _call_any(10508, {"task_id": t0_id, "task_uid": t0_uid})
        self.assertNotIn(50006, d_unstarted)
        self.assertEqual(d_unstarted[30508][0]["task_uid"], "")
        self.assertTrue(
            any(str(t.get("task_uid")) == t0_uid for t in player_state.load_player(self.uid)["adventure"]["dispatch_tasks"])
        )

        # Start task via 10507, then attempt speedup with insufficient XianYu (0) -> rejected, task stays state=1
        p_uid = player_state.load_player(self.uid)["partners"][0]["uid"]
        _call_any(10507, {"task_id": t0_id, "task_uid": t0_uid, "uids": [p_uid]})
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000003", 0))
        d_poor = _call_any(10508, {"task_id": t0_id, "task_uid": t0_uid})
        self.assertNotIn(50006, d_poor)
        self.assertEqual(d_poor[30508][0]["task_uid"], "")
        self.assertTrue(
            any(str(t.get("task_uid")) == t0_uid and int(t.get("state", 0)) == 1 for t in player_state.load_player(self.uid)["adventure"]["dispatch_tasks"])
        )

        # Restore XianYu -> speedup claim succeeds, task popped, partner freed, second claim rejected
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000003", jade0))
        d_ok = _call_any(10508, {"task_id": t0_id, "task_uid": t0_uid})
        self.assertIn(50006, d_ok)
        self.assertEqual(d_ok[30508][0]["task_uid"], t0_uid)
        self.assertFalse(
            any(str(t.get("task_uid")) == t0_uid for t in player_state.load_player(self.uid)["adventure"]["dispatch_tasks"])
        )
        d_dup = _call_any(10508, {"task_id": t0_id, "task_uid": t0_uid})
        self.assertNotIn(50006, d_dup)

        # 2) 11150 Req_Ad_Post capped at 5/day and resets next day
        for _ in range(5):
            d_ad = _call_any(11150, {"params": "ad_1"})
            self.assertIn(50006, d_ad)
        d_ad6 = _call_any(11150, {"params": "ad_6"})
        self.assertNotIn(50006, d_ad6)

        # 3) 11315 Req_Chat_Redbag_Send deduplicates by id
        d_rb1 = _call_any(11315, {"id": "rb_r5_1"})
        self.assertEqual(d_rb1[31315][0]["success"], 1)
        d_rb2 = _call_any(11315, {"id": "rb_r5_1"})
        self.assertEqual(d_rb2[31315][0]["success"], 0)
        self.assertNotIn(50006, d_rb2)

        # 4) 16309 Req_WanJie_Exchange capped at 10 per key
        d_ex1 = _call_any(16309, {"msg": 1, "exchange": {"key": "k_r5", "value": 10}})
        self.assertIn(50006, d_ex1)
        d_ex2 = _call_any(16309, {"msg": 1, "exchange": {"key": "k_r5", "value": 1}})
        self.assertNotIn(50006, d_ex2)

        # 5) 16505 Req_Zhulu_Gift_Get once/day + 18204 per-player daily + 18808 per-key daily
        self.assertIn(50006, _call_any(16505, {"msg": 1}))
        self.assertNotIn(50006, _call_any(16505, {"msg": 1}))

        self.assertIn(50006, _call_any(18204, {"playid": "rob_r5"}))
        self.assertNotIn(50006, _call_any(18204, {"playid": "rob_r5"}))

        d_f1 = _call_any(18808, {"type": 1, "key": "k_fly"})
        self.assertEqual(d_f1[50022][0]["success"], 1)
        d_f2 = _call_any(18808, {"type": 1, "key": "k_fly"})
        self.assertEqual(d_f2[50022][0]["success"], 0)
        self.assertNotIn(50006, d_f2)

        # 6) Simulate calendar day rollover -> daily caps reset cleanly
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        self.assertIn(50006, _call_any(11150, {"params": "ad_next_day"}))
        self.assertIn(50006, _call_any(16505, {"msg": 1}))
        self.assertIn(50006, _call_any(18204, {"playid": "rob_r5"}))
        self.assertEqual(_call_any(18808, {"type": 1, "key": "k_fly"})[50022][0]["success"], 1)

    def test_24_r6_full_system_multiday_week_month_clock_regression(self) -> None:
        """Verify continuous 3-day + cross-month + cross-ISO-week clock progression across all 11 systems."""
        import datetime
        import time
        from unittest import mock as _umock

        all_h: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(all_h)

        def _call_any(mid: int, payload: dict[str, Any] | None = None) -> dict[int, list[dict[str, Any]]]:
            raw = proto_schema.encode_by_id(mid, payload or {}) if payload is not None else b""
            pkts = all_h[mid](self.sess, raw)
            out: dict[int, list[dict[str, Any]]] = {}
            for _k, oid, ob in pkts:
                out.setdefault(oid, []).append(proto_schema.decode_by_id(oid, ob))
            return out

        real_localtime = time.localtime
        real_strftime = time.strftime
        cur_dt = [datetime.datetime(2026, 12, 29, 10, 0, 0)]  # Tue, ISO 2026-W53, 2026-12

        class _FakeDate(datetime.date):
            @classmethod
            def today(cls) -> datetime.date:
                d = cur_dt[0]
                return cls(d.year, d.month, d.day)

        def _fake_time() -> float:
            return cur_dt[0].timestamp()

        def _fake_localtime(secs: float | None = None) -> time.struct_time:
            return cur_dt[0].timetuple() if secs is None else real_localtime(secs)

        def _fake_strftime(fmt: str, t: Any = None) -> str:
            return real_strftime(fmt, cur_dt[0].timetuple()) if t is None else real_strftime(fmt, t)

        with (
            _umock.patch("datetime.date", _FakeDate),
            _umock.patch("time.time", side_effect=_fake_time),
            _umock.patch("time.localtime", side_effect=_fake_localtime),
            _umock.patch("time.strftime", side_effect=_fake_strftime),
        ):
            # Seed guild currency (1033014 weekly) & monthly token 203005202 (1041014 monthly)
            def _seed_shop_tokens(st: dict) -> None:
                player_state.modify_currency(st, 200000007, 60000)
                player_state.add_item(st, 203005202, count=5000)

            player_state.mutate_player(self.uid, _seed_shop_tokens)

            # --- Day 1: 2026-12-29 (Tue, ISO 2026-W53, Month 2026-12) ---
            _call_any(11002, {"id": 102})
            _call_any(11002, {"id": 199})
            self.assertEqual(_call_any(11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 0)
            self.assertEqual(_call_any(11103, {"id": 9900104, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9900104, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 0)

            _call_any(11002, {"id": 302})
            _call_any(11002, {"id": 303})
            self.assertEqual(_call_any(11103, {"id": 9000201, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9000201, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 0)
            self.assertEqual(_call_any(11103, {"id": 9000202, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9000202, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 0)

            self.assertEqual(_call_any(11103, {"id": 3000501, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 3000501, "infos": [{"key": "get", "value": "2"}]})[31103][0]["success"], 0)

            self.assertEqual(_call_any(11002, {"id": 317})[31002][0]["success"], 1)
            self.assertEqual(_call_any(11002, {"id": 317})[31002][0]["success"], 0)
            self.assertEqual(_call_any(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 0)

            self.assertEqual(_call_any(20808, {"type": 1})[40808][0]["free"], 0)
            wk_free = [_call_any(11103, {"id": 9900105, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"] for _ in range(2)]
            self.assertEqual(wk_free, [1, 0])
            wk_paid = [_call_any(11002, {"id": 305})[31002][0]["success"] for _ in range(4)]
            self.assertEqual(wk_paid, [1, 1, 1, 0])
            self.assertEqual(_call_any(11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 0)

            for _ in range(3):
                _call_any(13305, None)
            self.assertNotIn(50006, _call_any(13305, None))
            self.assertEqual(_call_any(10503, {"msg": 2})[30503][0]["free_times"], 0)
            _call_any(10902, {"keyname": 1, "indexname": "1"})
            d1_max_stage = int(player_state.load_player(self.uid)["daily_fb"]["max_stage"]["1"])
            self.assertGreaterEqual(d1_max_stage, 2)

            self.assertEqual(_call_any(11402, {"id": 1010011, "num": 5, "type": 0, "istips": 1})[31402][0]["success"], 1)
            self.assertEqual(_call_any(11402, {"id": 1010011, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 0)
            self.assertEqual(_call_any(11402, {"id": 1033014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 1)
            self.assertEqual(_call_any(11402, {"id": 1033014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 0)
            self.assertEqual(_call_any(11402, {"id": 1041014, "num": 10, "type": 0, "istips": 1})[31402][0]["success"], 1)
            self.assertEqual(_call_any(11402, {"id": 1041014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 0)

            # --- Day 2: 2026-12-30 (Wed, same ISO week, same month) ---
            cur_dt[0] = datetime.datetime(2026, 12, 30, 10, 0, 0)
            self.assertEqual(_call_any(11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9900104, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9000201, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9000202, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11002, {"id": 317})[31002][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 3000501, "infos": [{"key": "get", "value": "2"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(20808, {"type": 0})[40808][0]["free"], 1)
            self.assertEqual(_call_any(20808, {"type": 1})[40808][0]["free"], 0)
            self.assertEqual(_call_any(11103, {"id": 9900105, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 0)
            self.assertEqual(_call_any(11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 0)
            self.assertIn(50006, _call_any(13305, None))
            self.assertIn(50006, _call_any(10502, None))
            self.assertEqual(_call_any(10503, {"msg": 1})[30503][0]["free_times"], 1)
            _call_any(10901, {"msg": 1})
            st_d2 = player_state.load_player(self.uid)
            self.assertEqual(int((st_d2["daily_fb"].get("used") or {}).get("1", 0)), 0)
            self.assertEqual(int(st_d2["daily_fb"]["max_stage"]["1"]), d1_max_stage)
            self.assertEqual(_call_any(11402, {"id": 1010011, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 1)
            self.assertEqual(_call_any(11402, {"id": 1033014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 0)
            self.assertEqual(_call_any(11402, {"id": 1041014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 0)

            # --- Day 3: 2026-12-31 (Thu, 3rd continuous day, same ISO week 2026-W53, same month 2026-12) ---
            cur_dt[0] = datetime.datetime(2026, 12, 31, 10, 0, 0)
            self.assertEqual(_call_any(11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11002, {"id": 317})[31002][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 3000501, "infos": [{"key": "get", "value": "3"}]})[31103][0]["success"], 1)
            self.assertEqual(len(player_state.load_player(self.uid)["welfare"]["recharge_days"]), 3)

            # --- Day 4: 2027-01-01 (Fri, NEW MONTH 2027-01, STILL ISO 2026-W53!) ---
            cur_dt[0] = datetime.datetime(2027, 1, 1, 10, 0, 0)
            self.assertEqual(_call_any(11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11402, {"id": 1041014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9900105, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 0)
            self.assertEqual(_call_any(11402, {"id": 1033014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 0)

            # --- Day 5: 2027-01-04 (Mon, NEW ISO WEEK 2027-W01, SAME MONTH 2027-01!) ---
            cur_dt[0] = datetime.datetime(2027, 1, 4, 10, 0, 0)
            self.assertEqual(_call_any(11103, {"id": 9900105, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 1)
            self.assertEqual(_call_any(11402, {"id": 1033014, "num": 1, "type": 0, "istips": 1})[31402][0]["success"], 1)
            self.assertEqual(_call_any(11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})[31103][0]["success"], 0)

            # Verify reload persistence & permanent progress preserved
            st_final = player_state.load_player(self.uid)
            wf_f = st_final["welfare"]
            self.assertTrue(wf_f["month_cards"]["9900103"]["active"])
            self.assertTrue(wf_f["month_cards"]["9900104"]["active"])
            self.assertTrue(wf_f["super_funds"]["9000201"]["active"])
            self.assertGreaterEqual(int(wf_f["super_funds"]["9000201"]["claimed_days"]), 2)
            self.assertEqual(int(st_final["daily_fb"]["max_stage"]["1"]), d1_max_stage)
            self.assertEqual(wf_f["last_reset_day"], "2027-01-04")
            self.assertEqual(wf_f["last_reset_week"], "2027-W01")
            self.assertEqual(wf_f["last_reset_month"], "2027-01")

    def test_25_r8_dianjin_cross_day_reset(self) -> None:
        """Round 8 Domain B: DianJin (11201/11202) resets all gear counts cleanly on calendar day rollover."""
        import time
        from handlers import mail_welfare_handlers
        mw_h: dict[int, Any] = {}
        mail_welfare_handlers.register(mw_h)

        def _call_mw(mid: int, payload: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
            out: dict[int, list[dict[str, Any]]] = {}
            body = proto_schema.encode_by_id(mid, payload)
            for _k, rmid, rbytes in mw_h[mid](self.sess, body):
                out.setdefault(rmid, []).append(proto_schema.decode_by_id(rmid, rbytes))
            return out

        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["currencies"].__setitem__("200000003", 50000),
                st.setdefault("dianjin", {}).update({"used_free": 3, "used_diamond": 100, "used_gears": {"1": 3, "2": 10, "3": 10}}),
                st.setdefault("welfare", {}).__setitem__("last_reset_day", time.strftime("%Y-%m-%d")),
            ),
        )
        r0 = _call_mw(11201, {"msg": 1})[31201][0]
        rem0 = {str(kv["key"]): int(kv["value"]) for kv in r0["dj_list"]}
        self.assertEqual(rem0["1"], 0)
        self.assertEqual(rem0["2"], 0)
        # Exhausted gear 1 must NOT grant gold
        g_pre = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self.assertNotIn(50006, _call_mw(11202, {"uid": "1"}))
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), g_pre)
        # Cross-day rollover restores all 3 gears!
        player_state.mutate_player(self.uid, lambda st: st["welfare"].__setitem__("last_reset_day", "2020-01-01"))
        r1 = _call_mw(11201, {"msg": 1})[31201][0]
        rem1 = {str(kv["key"]): int(kv["value"]) for kv in r1["dj_list"]}
        self.assertGreater(rem1["1"], 0)
        self.assertGreater(rem1["2"], 0)
        r_get = _call_mw(11202, {"uid": "1"})
        self.assertIn(50006, r_get)
        self.assertGreater(int(player_state.load_player(self.uid)["currencies"]["200000002"]), g_pre)

        # Round 8 Domain C: 11524 count<=0 & out-of-range ext rejected without consuming item; 11559 rejects invalid gift_id
        player_state.mutate_player(self.uid, lambda st: player_state.add_item(st, 202000111, 2))
        _, r_bad_cnt = self._call(11524, {"cid": 202000111, "count": 0, "ext": "1"})
        self.assertEqual(r_bad_cnt[31524][0]["success"], 0)
        _, r_bad_ext = self._call(11524, {"cid": 202000111, "count": 1, "ext": "99"})
        self.assertEqual(r_bad_ext[31524][0]["success"], 0)
        # Verify item count still 2
        rem_choose = sum(int(it.get("count", 0)) for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == 202000111)
        self.assertEqual(rem_choose, 2)
        # Valid ext="2" succeeds and decrements count to 1
        _, r_ok_ext = self._call(11524, {"cid": 202000111, "count": 1, "ext": "2"})
        self.assertEqual(r_ok_ext[31524][0]["success"], 1)
        rem_choose2 = sum(int(it.get("count", 0)) for it in player_state.load_player(self.uid)["bag"] if int(it.get("cid", 0)) == 202000111)
        self.assertEqual(rem_choose2, 1)


if __name__ == "__main__":
    unittest.main()
