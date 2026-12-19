"""2026 Wave 14 regression tests: isolated disk persistence (9 core protocols) + Wave 14 20-UI contracts.

Tests that exercise ``persist=True`` ALWAYS redirect ``player_state.SAVE_DIR`` to a
temporary directory and use an isolated test UID (``__activity_wave14_persist__``);
``mockserver/save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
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
from handlers import shop_bag_handlers as sb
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


class Official2026Wave14PersistTests(unittest.TestCase):
    """Real disk JSON persistence across all 9 core protocols in wave14_spec.md §2."""

    TEST_UID = "__activity_wave14_persist__"

    def setUp(self) -> None:
        self._prod_save = ROOT / "save_shjtest.json"
        self._prod_stat_before = (
            (self._prod_save.stat().st_size, self._prod_save.stat().st_mtime_ns)
            if self._prod_save.exists()
            else None
        )
        self._tmpdir = tempfile.TemporaryDirectory(prefix="shj_wave14_persist_")
        self._save_dir_patch = mock.patch.object(player_state, "SAVE_DIR", self._tmpdir.name)
        self._save_dir_patch.start()
        self.save_path = Path(player_state._save_path(self.TEST_UID))

        def _init_role(st: dict) -> None:
            st["role"]["level"] = 60
            st["role"]["open_day"] = 7

        # Initialize real save file on disk inside tmpdir.
        player_state.load_player_with_resets(self.TEST_UID, persist=True)
        player_state.mutate_player(self.TEST_UID, _init_role)
        self.sess = SimpleNamespace(uid=self.TEST_UID)

    def tearDown(self) -> None:
        self._save_dir_patch.stop()
        self._tmpdir.cleanup()
        if self._prod_stat_before is not None and self._prod_save.exists():
            stat_after = (self._prod_save.stat().st_size, self._prod_save.stat().st_mtime_ns)
            self.assertEqual(stat_after, self._prod_stat_before, "save_shjtest.json must NEVER be touched")

    def _call(self, handler_fn, req_id: int, payload: dict, sess: SimpleNamespace | None = None) -> tuple[dict[int, list[dict]], dict]:
        raw = proto_schema.encode_by_id(req_id, payload)
        pkts = handler_fn(sess or self.sess, raw)
        disk_state = json.loads(self.save_path.read_text(encoding="utf-8"))
        return _decode_packets(pkts), disk_state

    def test_01_disk_persistence_9_core_protocols_and_reload_dup_guard(self) -> None:
        self.assertTrue(self.save_path.exists())
        self.assertEqual(os.path.dirname(str(self.save_path)), self._tmpdir.name)

        # --- Phase A: Write all 9 core protocols to real disk JSON ---
        # Activate cumulative recharge >= 30 RMB (305) for 9900103 + 9900101 double signin
        d_305, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 305})
        self.assertEqual(d_305[31002][0]["success"], 1)

        # 1) 9900101: sign-in day 1 + recharge double -> fully claimed
        d_991_a, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_991_a[31103][0]["success"], 1)
        d_991_b, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_991_b[31103][0]["success"], 1)

        # 2) 9900103: Honor Subscription daily claim
        d_993, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_993[31103][0]["success"], 1)

        # 3) 9900110: Lifetime Card -> head_frame 60100014 + today's mail
        d_9910, st_9910 = self._call(mw._handle_11002_charge_item, 11002, {"id": 9900110})
        self.assertEqual(d_9910[31002][0]["success"], 1)
        self.assertIn(60100014, [int(x) for x in st_9910.get("head_frames", [])])
        today_str = datetime.date.today().strftime("%Y-%m-%d")
        self.assertTrue(any(m.get("id") == f"lifetime_9900110_{today_str}" for m in st_9910.get("mails", [])))

        # 4) 9000002: First Charge day 1 (recharge 900000961 -> claim get="6")
        d_fc_rc, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 900000961})
        self.assertEqual(d_fc_rc[31002][0]["success"], 1)
        d_fc_clm, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_fc_clm[31103][0]["success"], 1)

        # 5) 9000601: Battle Pass buy (701) + one-key claim (get_all="")
        d_bp_rc, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 701})
        self.assertEqual(d_bp_rc[31002][0]["success"], 1)
        d_bp_all, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000601, "infos": [{"key": "get_all", "value": ""}]})
        self.assertEqual(d_bp_all[31103][0]["success"], 1)

        # 6) 4500301 + 4500501: Archaeology Order tier 1 + Exchange 1#2 (-40000 203002306 -> +2 203002331)
        d_453, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_453[31103][0]["success"], 1)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002306, 40000))
        d_455, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500501, "infos": [{"key": "get", "value": "1#2"}]})
        self.assertEqual(d_455[31103][0]["success"], 1)

        # 7) 9900107 / 11004: Daily free gift (type=1 -> meirili=0)
        d_mr, _ = self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 1})
        self.assertEqual(d_mr[31004][0]["success"], 1)

        # 8) 11559(450040200): Free common gift bag (+50 jade)
        d_11559, _ = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": 450040200})
        self.assertIn(50006, d_11559)

        # 9) 9001201: New 7-day target one_key + schedule box
        d_912, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001201, "infos": [{"key": "one_key", "value": "1"}]})
        self.assertEqual(d_912[31103][0]["success"], 1)
        d_912_i, _ = self._call(mw._handle_11143_activity_info, 11143, {"id": 9001201, "main_id": 9001201, "params": 0})
        kv_912 = {x["key"]: x["value"] for x in d_912_i[31143][0]["infos"]}
        first_mv = kv_912["schedule"].split("_")[0].split("#")[0]
        if int(kv_912["done"]) >= int(first_mv):
            d_912_bx, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001201, "infos": [{"key": "schedule", "value": first_mv}]})
            self.assertEqual(d_912_bx[31103][0]["success"], 1)

        # --- Phase B: Snapshot real disk file & simulate fresh session reload ---
        raw_disk_before = self.save_path.read_text(encoding="utf-8")
        baseline = json.loads(raw_disk_before)
        jade_base = _currency(baseline, 200000003)
        bag_2331_base = _bag_count(baseline, 203002331)
        bag_2306_base = _bag_count(baseline, 203002306)
        frames_base = list(baseline.get("head_frames", []))
        cb_base = dict((baseline.get("welfare") or {}).get("charge_bought") or {})

        # Fresh session loading directly from JSON on disk via load_player_with_resets(persist=True)
        fresh_sess = SimpleNamespace(uid=self.TEST_UID)
        reloaded = player_state.load_player_with_resets(self.TEST_UID, persist=True)
        self.assertEqual(_currency(reloaded, 200000003), jade_base)
        self.assertEqual(_bag_count(reloaded, 203002331), bag_2331_base)
        self.assertEqual(_bag_count(reloaded, 203002306), bag_2306_base)
        self.assertEqual(reloaded["head_frames"], frames_base)
        self.assertEqual(reloaded["welfare"]["charge_bought"], cb_base)
        self.assertTrue(reloaded["welfare"]["month_cards"]["9900103"]["active"])
        self.assertEqual(reloaded["welfare"]["month_cards"]["9900103"]["claimed_days"], 1)
        self.assertTrue(reloaded["welfare"]["lifetime_cards"]["9900110"]["active"])
        self.assertEqual(reloaded["welfare"]["shengling_unlocked"]["9000601"], 1)

        # --- Phase C: UI info checks show persisted claimed states & duplicate attempts are blocked ---
        infos_991 = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900101}, fresh_sess)[0][31102][0]["infos"]
        day1_991 = infos_991[0]["value"].split("_")[0]
        self.assertTrue(day1_991.startswith("1#2#"))
        self.assertNotEqual(day1_991, "1#2#1")
        self.assertIn("1", reloaded["seven_day"]["sign_recharge_claimed"])

        kv_9910 = {x["key"]: x["value"] for x in self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900110}, fresh_sess)[0][31102][0]["infos"]}
        self.assertEqual(kv_9910["state"], "1")

        kv_11003 = {x["key"]: x["value"] for x in self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1}, fresh_sess)[0][31003][0]["infos"]}
        self.assertEqual(kv_11003["meirili"], "0")

        kv_455 = {x["key"]: x["value"] for x in self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4500501}, fresh_sess)[0][31102][0]["infos"]}
        self.assertIn("1#1#28", kv_455["state"])

        # Re-attempt every one of the 9 protocols -> ALL must be blocked
        dup_checks = [
            (wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]}, 31103),
            (wh._handle_11103_get_activity_award, 11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]}, 31103),
            (mw._handle_11002_charge_item, 11002, {"id": 9900110}, 31002),
            (wh._handle_11103_get_activity_award, 11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]}, 31103),
            (wh._handle_11103_get_activity_award, 11103, {"id": 9000601, "infos": [{"key": "get_all", "value": ""}]}, 31103),
            (wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "get", "value": "1"}]}, 31103),
            (wh._handle_11103_get_activity_award, 11103, {"id": 4500501, "infos": [{"key": "get", "value": "1#2"}]}, 31103),
            (mw._handle_11004_charge_gift_get, 11004, {"type": 1}, 31004),
            (wh._handle_11103_get_activity_award, 11103, {"id": 9001201, "infos": [{"key": "one_key", "value": "1"}]}, 31103),
        ]
        for fn, req_id, payload, rsp_id in dup_checks:
            d_dup, _ = self._call(fn, req_id, payload, fresh_sess)
            self.assertEqual(d_dup[rsp_id][0]["success"], 0, f"dup should be blocked for {req_id} {payload}")

        d_11559_dup, _ = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": 450040200}, fresh_sess)
        self.assertEqual(d_11559_dup, {})

        # Verify disk currencies / bag / head_frames / charge_bought did NOT change after duplicate attempts
        after_dups = json.loads(self.save_path.read_text(encoding="utf-8"))
        self.assertEqual(_currency(after_dups, 200000003), jade_base)
        self.assertEqual(_bag_count(after_dups, 203002331), bag_2331_base)
        self.assertEqual(_bag_count(after_dups, 203002306), bag_2306_base)
        self.assertEqual(after_dups.get("head_frames", []), frames_base)
        self.assertEqual((after_dups.get("welfare") or {}).get("charge_bought") or {}, cb_base)


class Official2026Wave14OpenListTests(unittest.TestCase):
    """In-memory Wave 14 20-UI open_list mounts & 11102/11103 protocol contracts."""

    TEST_UID = "__activity_wave14_openlist__"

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

    def test_02_wave14_open_list_20_new_mounts_and_11102_contracts(self) -> None:
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        ol = d_open[31101][0]["open_list"]
        main_ids = [int(g["key"]) for g in ol]
        self.assertEqual(len(main_ids), len(set(main_ids)), "duplicate main_id in 31101 open_list")

        ol_map = {
            int(g["key"]): [str(it["key"]) for it in (g.get("value") or [])]
            for g in ol
        }
        for mid, subs in ol_map.items():
            self.assertEqual(len(subs), len(set(subs)), f"duplicate child in main_id={mid}")

        expected_mounts = {
            9001200: [
                "3100001", "4090564", "4090767", "4098101", "4098266",
                "4108468", "4300101", "6020201", "7130301", "7130401",
                "8012301", "8013801", "8014809", "8015206", "8230101",
                "8240101",
            ],
            9000200: ["9000204"],
            900000: ["4100067", "7500101", "8990001", "9001254", "9000034", "9000086"],
            4100067: ["4100067"],
            7500101: ["7500101"],
            8990001: ["8990001"],
        }
        all_wave14_ids: list[int] = []
        for mid, subs in expected_mounts.items():
            self.assertIn(mid, ol_map)
            for s in subs:
                self.assertIn(s, ol_map[mid], f"{s} missing from open_list[{mid}]")
                all_wave14_ids.append(int(s))
        self.assertNotIn("8990001", ol_map[9001200])

        # Standalone entries 4100067 / 7500101 / 8990001 must NOT appear in activity_left_bottom (prevent boot 404)
        left_bottom = config_loader.get_table("activity_left_bottom") or {}
        if isinstance(left_bottom, dict):
            lb_str = json.dumps(left_bottom, ensure_ascii=False)
            self.assertNotIn("4100067", lb_str)
            self.assertNotIn("7500101", lb_str)
            self.assertNotIn("8990001", lb_str)

        for aid in sorted(set(all_wave14_ids)):
            d_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": aid})
            self.assertGreater(len(d_info[31102][0]["infos"]), 0, f"11102 infos empty for {aid}")

        # Contract check 1: 4100067 (灾厄来袭) role_* 6-seg + award_* 3-seg + count/help 2-seg
        d_41, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4100067})
        kv_41 = {x["key"]: x["value"] for x in d_41[31102][0]["infos"]}
        cnt_parts = kv_41["count"].split("_")
        self.assertEqual(len(cnt_parts), 2)
        self.assertTrue(all(p.isdigit() for p in cnt_parts))
        hlp_parts = kv_41["help"].split("_")
        self.assertEqual(len(hlp_parts), 2)
        self.assertTrue(all(p.isdigit() for p in hlp_parts))
        role_keys_41 = [k for k in kv_41 if k.startswith("role_")]
        award_keys_41 = [k for k in kv_41 if k.startswith("award_")]
        self.assertGreaterEqual(len(role_keys_41), 1)
        self.assertEqual(len(role_keys_41), len(award_keys_41))
        for rk in role_keys_41:
            r_parts = kv_41[rk].split("#")
            self.assertEqual(len(r_parts), 6, f"4100067 {rk} must be 6-part: {kv_41[rk]}")
            self.assertTrue(r_parts[0].isdigit() and r_parts[1].isdigit())
            self.assertTrue(bool(r_parts[2]) and "undefined" not in r_parts[2])
            self.assertTrue(r_parts[3].isdigit() and r_parts[4].isdigit() and r_parts[5].isdigit())
        for ak in award_keys_41:
            aw_segs = [s for s in kv_41[ak].split("_") if s]
            self.assertGreaterEqual(len(aw_segs), 1)
            for seg in aw_segs:
                a_parts = seg.split("#")
                self.assertEqual(len(a_parts), 3)
                self.assertTrue(a_parts[0].isdigit() and a_parts[1] in ("0", "1", "2") and a_parts[2].isdigit())

        # Contract check 2: 8990001 (LiveWindow) state="0"->"1", day="7", dup blocked
        d_89_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8990001})
        kv_89 = {x["key"]: x["value"] for x in d_89_i[31102][0]["infos"]}
        self.assertEqual(kv_89["state"], "0")
        self.assertEqual(kv_89["day"], "7")
        d_89_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8990001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_89_g[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_89_g[31103][0]["infos"]}["state"], "1")
        d_89_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8990001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_89_dup[31103][0]["success"], 0)

        # Contract check 3: 9000204 (飞升基金328) recharge pushes 31102 + 31103 state=1 -> claim day 1 -> state=2 & dup guard
        d_rc, st_rc = self._call(mw._handle_11002_charge_item, 11002, {"id": 9000204})
        self.assertEqual(d_rc[31002][0]["success"], 1)
        self.assertTrue(st_rc["welfare"]["super_funds"]["9000204"]["active"])
        self.assertEqual(len([p for p in d_rc.get(31102, []) if p.get("id") == 9000204]), 1)
        p31103 = [p for p in d_rc.get(31103, []) if p.get("id") == 9000204]
        self.assertEqual(len(p31103), 1)
        self.assertEqual({x["key"]: x["value"] for x in p31103[0]["infos"]}["state"], "1")
        d_clm, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000204, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_clm[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_clm[31103][0]["infos"]}["state"], "2")
        d_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000204, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dup[31103][0]["success"], 0)

        # Contract check 4: libao_2 (djqFlag path) one_key_buy_id 410111299 marks 410/411/41299 & cross-day resets
        d_ok2, st_ok2 = self._call(mw._handle_11002_charge_item, 11002, {"id": 410111299})
        self.assertEqual(d_ok2[31002][0]["success"], 1)
        for sub_rid in ("410", "411", "41299"):
            self.assertGreater(int((st_ok2["welfare"]["charge_bought"] or {}).get(sub_rid, 0) or 0), 0)
        d_sub_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 410})
        self.assertEqual(d_sub_dup[31002][0]["success"], 0)
        daily_ids = mw._iter_all_libao_daily_rc_ids((config_loader.get_table("welfareConfig") or {}).get("libao") or {})
        self.assertTrue({"410", "411", "41299", "410111299"}.issubset(daily_ids))

        # Contract check 5: 11003 must emit cycle_grade BEFORE limits/limits2 (DayWelfareSecView sequential switch)
        d_11003, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
        keys_order = [x["key"] for x in d_11003[31003][0]["infos"]]
        self.assertEqual(keys_order[0], "cycle_grade")
        self.assertLess(keys_order.index("cycle_grade"), keys_order.index("limits"))
        self.assertLess(keys_order.index("cycle_grade"), keys_order.index("limits2"))
        # With fsStage>0 (even at open_day=7), cycle_grade stays "1" to match gift_bag_fly["1"]
        player_state.mutate_player(self.TEST_UID, lambda st: st.setdefault("feisheng", {}).__setitem__("stage", 1))
        d_11003_fly, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
        self.assertEqual(d_11003_fly[31003][0]["infos"][0]["key"], "cycle_grade")
        self.assertEqual(d_11003_fly[31003][0]["infos"][0]["value"], "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
