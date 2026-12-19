"""2026 基础功能回归（非活动）：普通招募、非法充值占位行、宗族BOSS默认包。

全部使用隔离测试存档，不触碰 shjtest。
"""
from __future__ import annotations

import copy
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import proto_schema
import mock_ws
import player_state


class _Sess:
    def __init__(self, uid):
        self.uid = uid


class BasicFunction2026Tests(unittest.TestCase):
    UID = "__basic_function_2026_test__"

    def setUp(self):
        for suffix in ("", ".bak"):
            path = Path(player_state._save_path(self.UID) + suffix)
            if path.exists():
                path.unlink()
        player_state.save_player(self.UID, player_state.load_player(self.UID))

    def tearDown(self):
        for suffix in ("", ".bak"):
            path = Path(player_state._save_path(self.UID) + suffix)
            if path.exists():
                path.unlink()

    def _call(self, mid, obj):
        sess = _Sess(self.UID)
        body = proto_schema.encode_by_id(mid, obj)
        return [(rid, proto_schema.decode_by_id(rid, b)) for _, rid, b in mock_ws.HANDLERS[mid](sess, body)]

    def test_01_normal_recruit_roll_has_no_nameerror(self):
        # _roll_single_partner must accept the exact_weights keyword its
        # callers use; ordinary 10602 recruitment previously raised NameError.
        from handlers import recruit_handlers as rh
        rc = rh._get_recruit_cfg()
        sub = rh._get_pool_subcfg(1, 1)
        rec = {}
        cid = rh._roll_single_partner(1, sub, rec, __import__("config_loader").get_table("partnerConfig"))
        self.assertIsInstance(cid, int)
        self.assertGreater(cid, 0)

    def test_02_illegal_recharge_sentinel_is_rejected(self):
        # 2026 rechargeConfig contains a sentinel id=999999 named 非法充值.
        # It must not succeed, grant props, or be recorded in charge_bought.
        out = self._call(11002, {"id": 999999})
        body = dict(out)[31002]
        self.assertEqual(body["success"], 0)
        self.assertNotIn("999999", (player_state.load_player(self.UID).get("welfare") or {}).get("charge_bought") or {})

    def test_03_guild_boss_challenge_default_payload_does_not_crash(self):
        # guildConfig.active.boss is a chapter-keyed object in 2026 (with
        # scalar metadata such as free_num); an empty fubenid must not be
        # treated as a boss row dict and throw AttributeError.
        sess = _Sess(self.UID)
        pkts = mock_ws.HANDLERS[11823](sess, b"")
        self.assertTrue(pkts)
        self.assertIn(31823, [rid for _, rid, _ in pkts])

    def test_04_tower_next_floor_win_advances_and_awards(self):
        # 2026 GoTowerCache: tower.floor/max_floor == highest cleared floor.
        # With floor=1 the UI offers floor 10002 (=10000+floor+1). Winning it
        # must set floor/max_floor=2 and grant the floor award in the same op.
        before = player_state.load_player(self.UID)
        bag_201000002 = sum(int(x.get("count", 0)) for x in before.get("bag", []) if int(x.get("cid", 0)) == 201000002)
        out = dict(self._call(11604, {"towerid": 10002, "challengetype": 1}))
        self.assertEqual(out[50001]["result"], 1)
        self.assertEqual(out[31604]["towerid"], 10002)
        after = player_state.load_player(self.UID)
        self.assertEqual(after["tower"]["floor"], 2)
        self.assertEqual(after["tower"]["max_floor"], 2)
        after_bag = sum(int(x.get("count", 0)) for x in after.get("bag", []) if int(x.get("cid", 0)) == 201000002)
        self.assertEqual(after_bag, bag_201000002 + 5)

        # Replaying the already-cleared target must not advance or award again.
        out2 = dict(self._call(11604, {"towerid": 10002, "challengetype": 1}))
        self.assertEqual(out2.get(50006, []), [])
        self.assertEqual(player_state.load_player(self.UID)["tower"]["floor"], 2)

    def test_05_tower_sweep_latest_cleared_floor_and_exhaustion(self):
        # A cleared floor 2 is a valid sweep target (2026 floor/max_floor = last
        # cleared, unlike level 3 which is still a challenge). Exactly two
        # free sweeps should remain in this isolated fixture.
        import copy
        st = player_state.load_player(self.UID)
        st["tower"].update({"floor": 2, "max_floor": 2, "today_counts": 2})
        player_state.save_player(self.UID, st)
        before_qxd = int(st["currencies"].get("200000009", 0))
        before_stone = int(st["currencies"].get("200000002", 0))
        for i in range(2):
            r = dict(self._call(11604, {"towerid": 10002, "challengetype": 2}))
            self.assertIn(50006, r, f"sweep {i+1} must grant")
            self.assertEqual(r[50006].get("type"), 1)
            st = player_state.load_player(self.UID)
            self.assertEqual(st["tower"]["today_counts"], 1 - i)
            self.assertEqual(st["tower"]["floor"], 2)
            self.assertEqual(int(st["currencies"]["200000009"]), before_qxd + 1000 * (i + 1))
            self.assertEqual(int(st["currencies"]["200000002"]), before_stone + 2500 * (i + 1))
        r = dict(self._call(11604, {"towerid": 10002, "challengetype": 2}))
        self.assertNotIn(50006, r)
        after = player_state.load_player(self.UID)
        self.assertEqual(after["tower"]["today_counts"], 0)
        self.assertEqual(after["currencies"]["200000009"], before_qxd + 2000)
        self.assertEqual(after["currencies"]["200000002"], before_stone + 5000)

    def test_06_tower_sweep_clamps_newer_request_to_highest_cleared(self):
        st = player_state.load_player(self.UID)
        st["tower"].update({"floor": 2, "max_floor": 2, "today_counts": 2})
        player_state.save_player(self.UID, st)
        r = dict(self._call(11604, {"towerid": 10004, "challengetype": 2}))
        self.assertIn(50006, r)
        after = player_state.load_player(self.UID)
        self.assertEqual(after["tower"]["floor"], 2)
        self.assertEqual(after["tower"]["today_counts"], 1)
        # Customer's highest cleared floor is 2: same rewards as row 10002.
        self.assertEqual(int(after["currencies"]["200000009"]) - int(st["currencies"].get("200000009", 0)), 1000)
        self.assertEqual(int(after["currencies"]["200000002"]) - int(st["currencies"].get("200000002", 0)), 2500)

    def test_07_artifact_base_list_uses_current_config_and_does_not_mark_owned(self):
        # Legacy save has shenqi.unlocked=[1], which is not a new artifact id.
        # All 33 public_id base tiers are visible to the 2026 tray; none owned yet.
        out = dict(self._call(17201, {"msg": 1}))[37201]["sqdatas"]
        from config_loader import get_table
        art = get_table("artifactConfig")
        self.assertEqual(len(out), 33)
        self.assertTrue(all(len(str(x["id"])) == 8 for x in out))
        expected_bases = [k for k in art if not any(str(c.get("next_id", "") or "") == k for c in art.values() if isinstance(c, dict))]
        self.assertEqual({x["id"] for x in out}, {int(k) for k in expected_bases})
        self.assertTrue(all(x["is_lock"] == 0 for x in out))
        self.assertNotIn("artifact_state", player_state.load_player(self.UID))

    def test_08_artifact_unlock_requires_and_consumes_real_material(self):
        # Isolated test fixture with real material for the vendor-defined root cost.
        # This seeds input only for this temporary save, never a live account.
        def seed(st):
            st["bag"] = [x for x in st.get("bag", []) if x.get("cid") not in (201000101, 201000102)]
            st["bag"].append({"uid": "item_201000101", "cid": 201000101, "count": 49, "level": 1, "type": 1, "action": 0})
            st["bag"].append({"uid": "item_201000102", "cid": 201000102, "count": 99, "level": 1, "type": 1, "action": 0})
        player_state.mutate_player(self.UID, seed)
        self._call(17202, {"shenqi_id": 12900101})
        self.assertEqual(player_state.load_player(self.UID).get("artifact_state", {}).get("owned", []), [])
        self.assertEqual(player_state.get_item_count(player_state.load_player(self.UID), 201000101), 49)
        player_state.mutate_player(self.UID, lambda st: next(x for x in st["bag"] if x.get("cid") == 201000101).__setitem__("count", 50))
        out = dict(self._call(17202, {"shenqi_id": 12900101}))
        self.assertIn(37202, out)
        self.assertIn(50003, out)
        st = player_state.load_player(self.UID)
        self.assertEqual(st["artifact_state"]["owned"], ["12900101"])
        self.assertEqual(st["artifact_state"]["levels"]["12900101"], 1)
        self.assertEqual(player_state.get_item_count(st, 201000101), 0)
        self.assertEqual(player_state.get_item_count(st, 201000102), 99)
        listed = dict(self._call(17201, {"msg": 1}))[37201]["sqdatas"]
        self.assertEqual([(x["is_lock"], x["level"]) for x in listed if x["id"] == 12900101], [(1, 1)])
        # Replay is idempotent; higher no-cost tiers and unknown ids don't grant.
        self._call(17202, {"shenqi_id": 12900101})
        self.assertEqual(player_state.get_item_count(player_state.load_player(self.UID), 201000101), 0)
        self._call(17202, {"shenqi_id": 12900102})
        self._call(17202, {"shenqi_id": 999999})
        self.assertEqual(player_state.load_player(self.UID)["artifact_state"]["owned"], ["12900101"])

    def test_09_new_artifact_awaken_endpoints_reject_unowned_and_legacy_id(self):
        # Both 17217 and 17221 route through _mutate_shenqi_awake; the old
        # fallback creates skills and power even if the new artifact is absent.
        before = player_state.load_player(self.UID)
        self.assertEqual(before["shenqi"].get("awakes", {}), {})
        for mid in (17217, 17221):
            for sq_id in (12900101, 1):
                r = dict(self._call(mid, {"shenqi_id": sq_id}))
                self.assertEqual(r[mid + 20000]["success"], 0)
                after = player_state.load_player(self.UID)
                self.assertEqual(after["shenqi"].get("awakes", {}), {})
                self.assertEqual(after["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
                self.assertEqual(after.get("artifact_state", {}).get("owned", []), [])

    def test_10_new_artifact_awaken_allows_existing_owned_fixture_only(self):
        # This only pins guards for the retained legacy awakening route;
        # staged costs/awakening progression remain a separate open item.
        st = player_state.load_player(self.UID)
        st["artifact_state"] = {"owned": ["12900101"], "levels": {"12900101": 1}, "active_id": "12900101"}
        player_state.save_player(self.UID, st)
        r = dict(self._call(17217, {"shenqi_id": 12900101}))
        self.assertEqual(r[37217]["success"], 1)
        a = player_state.load_player(self.UID)
        self.assertEqual(a["shenqi"]["awakes"]["12900101"]["awake_times"], 1)
        self.assertGreater(a["teams"]["1"]["combat"], st["teams"]["1"]["combat"])
        r = dict(self._call(17221, {"shenqi_id": 12900101}))
        self.assertEqual(r[37221]["success"], 1)
        self.assertEqual(player_state.load_player(self.UID)["shenqi"]["awakes"]["12900101"]["awake_times"], 2)

    def test_11_qilin_and_juexing_reject_unowned_without_skill_or_combat_change(self):
        # Legacy QiLin mutator could create awake state without owning the
        # artifact and give +500/+50 combat attributes, including for op 1.
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        st["shenqi"]["awakes"] = {}
        player_state.save_player(self.UID, st)
        for ops in ({"type": 1}, {"type": 2, "lock_id": "1_2"}, {"type": 3, "lock_id": "1"}):
            r = dict(self._call(17218, {"shenqi_id": 12900101, **ops}))
            self.assertEqual(r[37218].get("type", 0), 0)
            self.assertEqual(r[37218].get("skills", []), [])
            a = player_state.load_player(self.UID)
            self.assertEqual(a["shenqi"].get("awakes", {}), {})
            self.assertEqual(a["teams"]["1"]["combat"], st["teams"]["1"]["combat"])
        r = dict(self._call(17219, {"shenqi_id": 12900101}))
        self.assertEqual(r[37219]["success"], 0)
        self.assertEqual(player_state.load_player(self.UID)["shenqi"].get("awakes", {}), {})

    def test_12_qilin_owned_fixture_still_supports_legacy_basic_flow(self):
        # Preserve compatibility for an owned artifact; no paid reroll or new
        # awakening progression is claimed by this guard regression.
        st = player_state.load_player(self.UID)
        st["artifact_state"] = {"owned": ["12900101"], "levels": {"12900101": 1}, "active_id": "12900101"}
        st["shenqi"]["awakes"] = {}
        player_state.save_player(self.UID, st)
        for op in (1, 2, 3):
            r = dict(self._call(17218, {"shenqi_id": 12900101, "type": op, "lock_id": "1_2"}))
            self.assertEqual(r[37218].get("type"), op)
            self.assertTrue(r[37218].get("skills"))
        a = player_state.load_player(self.UID)
        self.assertGreater(a["teams"]["1"]["combat"], st["teams"]["1"]["combat"])
        self.assertEqual(a["shenqi"]["awakes"]["12900101"]["jx_state"], 1)

    def test_13_stone_mutation_rejects_unowned_and_preserves_old_record(self):
        # Existing legacy data is preserved, not treated as new ownership.
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        st["shenqi"]["stones"] = {"1": {"lv": 7, "stone_uid": "legacy_test"}}
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        for mid, req in (
            (17223, {"sq_id": 12900101, "idx": "1#1", "type": 1, "level": 1}),
            (17224, {"sq_id": 12900101, "cui_id": 1, "type": 1}),
            (17226, {"sq_id": 12900101, "idx": 1, "stone_uid": "s1", "type": 1}),
            (17228, {"sq_id": 12900101, "uid_list": "1#s1"}),
            (17229, {"uid": "legacy_test", "type": 1}),
        ):
            self._call(mid, req)
            after = player_state.load_player(self.UID)
            self.assertEqual(after["shenqi"]["stones"], before["shenqi"]["stones"], mid)
            self.assertEqual(after["teams"]["1"]["combat"], before["teams"]["1"]["combat"], mid)
            self.assertNotIn("artifact_state", after)

    def test_14_stone_and_attr_reads_do_not_substitute_legacy_id_for_new_owned(self):
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        player_state.save_player(self.UID, st)
        for sid in (12900101, 1, 999999):
            rstone = dict(self._call(17222, {"sq_id": sid}))[37222]
            self.assertEqual(rstone.get("props", []), [])
            self.assertEqual(rstone.get("stone_info", ""), "")
            self.assertEqual(rstone.get("score", 0), 0)
            rattr = dict(self._call(17231, {"sq_id": str(sid)}))[37231]
            self.assertEqual(rattr.get("attr_list", []), [])
            self.assertEqual(rattr.get("success"), 0)
        self.assertNotIn("artifact_state", player_state.load_player(self.UID))
        st["artifact_state"] = {"owned": ["12900101"], "levels": {"12900101": 1}, "active_id": "12900101"}
        player_state.save_player(self.UID, st)
        self.assertEqual(dict(self._call(17231, {"sq_id": "12900101"}))[37231]["success"], 1)
        self.assertEqual(dict(self._call(17231, {"sq_id": "1"}))[37231]["success"], 0)

    def test_15_makestone_info_and_up_do_not_fabricate_slots_for_unowned_artifact(self):
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        st["shenqi"].pop("stone_levels", None)
        st["shenqi"].pop("stones", None)
        st["shenqi"].pop("makestones", None)
        st["currencies"]["200000002"] = 5000
        player_state.save_player(self.UID, st)
        info = dict(self._call(17225, {"sq_id": 12900101}))[37225]
        self.assertEqual(info.get("stone_info", []), [])
        r = dict(self._call(17227, {"uid_list": ["12900101_1"], "type": 1}))
        self.assertEqual(r[37227]["success"], 0)
        after = player_state.load_player(self.UID)
        self.assertEqual(after["currencies"]["200000002"], 5000)
        self.assertEqual(after["shenqi"].get("stone_levels", {}), {})
        self.assertEqual(after["teams"]["1"]["combat"], st["teams"]["1"]["combat"])
        self.assertNotIn("artifact_state", after)

    def test_16_makestone_up_owned_fixture_keeps_legacy_success_path(self):
        st = player_state.load_player(self.UID)
        st["artifact_state"] = {"owned": ["12900101"], "levels": {"12900101": 1}, "active_id": "12900101"}
        st["shenqi"].setdefault("stone_levels", {})
        st["currencies"]["200000002"] = 5000
        player_state.save_player(self.UID, st)
        r = dict(self._call(17227, {"uid_list": ["12900101_1"], "type": 1}))
        self.assertEqual(r[37227]["success"], 1)
        after = player_state.load_player(self.UID)
        self.assertEqual(after["shenqi"]["stone_levels"]["12900101_1"], 2)
        self.assertEqual(after["currencies"]["200000002"], 4000)
        self.assertEqual(dict(self._call(17225, {"sq_id": 12900101}))[37225]["stone_info"],
                         [{"key": "1", "value": "2"}])

    def test_17_boss_attack_rejects_unknown_type_without_consuming_or_awarding(self):
        st = player_state.load_player(self.UID)
        st["pve_reset_date"] = time.strftime("%Y-%m-%d")
        st.setdefault("jingwu", {})["boss_attack_rob"] = {"count": 5, "score": 1000}
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        for t in (0, 7, -1, 3):
            r = dict(self._call(14103, {"type": t, "target_id": "rob1"}))
            self.assertEqual(r[34102].get("success"), 0, t)
            self.assertNotIn(50001, r)
            after = player_state.load_player(self.UID)
            self.assertEqual(after["jingwu"]["boss_attack_rob"]["count"], 5)
            self.assertEqual(after["currencies"], before["currencies"])
            self.assertEqual(after.get("battle_videos"), before.get("battle_videos"))
        r = dict(self._call(14103, {"type": 1, "target_id": "rob1"}))
        self.assertEqual(r[34102].get("success"), 1)
        self.assertEqual(player_state.load_player(self.UID)["jingwu"]["boss_attack_rob"]["count"], 4)

    def test_18_old_shenqi_upgrade_routes_do_not_mint_stats_without_ownership(self):
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        st["currencies"]["200000002"] = 999999
        for k in ("levels", "stars", "tf_levels", "tf_exp", "forge"):
            st["shenqi"].pop(k, None)
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        r = dict(self._call(17205, {"shenqi_id": 12900101, "times": 1}))
        self.assertEqual(r[37205].get("success"), 0)
        a = player_state.load_player(self.UID)
        self.assertEqual(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        self.assertEqual(a["currencies"]["200000002"], 999999)
        self.assertEqual(a["shenqi"].get("levels", {}).get("12900101"), None)
        r = dict(self._call(17208, {"shenqi_id": 12900101, "count": 10, "type": 1}))
        a = player_state.load_player(self.UID)
        self.assertEqual(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        self.assertEqual(a["currencies"]["200000002"], 999999)
        self.assertEqual(a["shenqi"].get("tf_levels", {}).get("12900101"), None)

    def test_19_old_shenqi_upgrade_owned_fixture_still_has_legacy_path(self):
        st = player_state.load_player(self.UID)
        st["artifact_state"] = {"owned": ["12900101"], "levels": {"12900101": 1}, "active_id": "12900101"}
        st["currencies"]["200000002"] = 999999
        for k in ("levels", "stars", "tf_levels", "tf_exp", "forge"):
            st["shenqi"].pop(k, None)
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        r = dict(self._call(17205, {"shenqi_id": 12900101, "times": 1}))
        self.assertEqual(r[37205].get("success"), 1)
        a = player_state.load_player(self.UID)
        self.assertEqual(a["shenqi"]["levels"]["12900101"], 2)
        self.assertEqual(a["currencies"]["200000002"], 994999)
        self.assertGreater(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        r = dict(self._call(17208, {"shenqi_id": 12900101, "count": 10, "type": 1}))
        a = player_state.load_player(self.UID)
        self.assertEqual(a["shenqi"]["tf_levels"]["12900101"], 1)
        self.assertEqual(a["currencies"]["200000002"], 984999)
        self.assertGreater(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])

    def test_20_fetter_bless_and_link_refuse_unowned_artifacts(self):
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        for k in ("fetters", "fetter_blessed", "links", "details"):
            st["shenqi"].pop(k, None)
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        r = dict(self._call(17215, {"sqid_arr": [12900101, 12900201]}))
        self.assertEqual(r[37215].get("sqfetter", []), [])
        self.assertEqual(r[37215].get("property", []), [])
        a = player_state.load_player(self.UID)
        self.assertEqual(a["shenqi"].get("fetters", []), [])
        self.assertEqual(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        r = dict(self._call(17216, {"sqitem_id": 12900101}))
        self.assertEqual(r[37216].get("sqitem_id"), 0)
        a = player_state.load_player(self.UID)
        self.assertEqual(a["shenqi"].get("fetter_blessed", []), [])
        self.assertEqual(a["shenqi"].get("fetters", []), [])
        self.assertEqual(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        r = dict(self._call(17233, {"super_code": 12900101, "position": 1, "link_code": 12900201}))
        a = player_state.load_player(self.UID)
        self.assertEqual(r, {})
        self.assertEqual(a["shenqi"].get("links", {}), {})
        self.assertEqual(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        self.assertNotIn("artifact_state", a)

    def test_21_fetter_bless_link_owned_fixture_keeps_legacy_behavior(self):
        st = player_state.load_player(self.UID)
        st["artifact_state"] = {"owned": ["12900101", "12900201"], "levels": {"12900101": 1, "12900201": 1}, "active_id": "12900101"}
        for k in ("fetters", "fetter_blessed", "links", "details"):
            st["shenqi"].pop(k, None)
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        r = dict(self._call(17215, {"sqid_arr": [12900101, 12900201]}))
        self.assertEqual(r[37215]["sqfetter"], [{"key": "12900101", "value": "12900101_12900201"}])
        a = player_state.load_player(self.UID)
        self.assertGreater(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])
        self._call(17216, {"sqitem_id": 12900101})
        self.assertIn(12900101, player_state.load_player(self.UID)["shenqi"].get("fetter_blessed", []))
        self._call(17233, {"super_code": 12900101, "position": 1, "link_code": 12900201})
        a = player_state.load_player(self.UID)
        self.assertEqual(a["shenqi"]["links"]["12900101"]["link_main"], 12900201)
        self.assertGreater(a["teams"]["1"]["combat"], before["teams"]["1"]["combat"])

    def test_22_shenjue_requires_ownership_and_refund_is_not_repeatable(self):
        st = player_state.load_player(self.UID)
        st.pop("artifact_state", None)
        st["currencies"]["200000002"] = 5000
        st["shenqi"].pop("details", None)
        player_state.save_player(self.UID, st)
        before = player_state.load_player(self.UID)
        for typ, opt in ((1, 1), (2, 1), (2, 2)):
            r = dict(self._call(17232, {"shenqi_id": 12900101, "type": typ, "opt": opt}))
            self.assertEqual(r[37232].get("id"), 0)
            self.assertEqual(r[37232].get("cid"), 0)
            self.assertEqual(r[37232].get("award"), "")
            self.assertNotIn(50006, r)
            self.assertEqual(player_state.load_player(self.UID), before)
        st["artifact_state"] = {"owned": ["12900101"], "levels": {"12900101": 1}, "active_id": "12900101"}
        player_state.save_player(self.UID, st)
        self._call(17232, {"shenqi_id": 12900101, "type": 1, "opt": 1})
        a = player_state.load_player(self.UID)
        self.assertEqual(a["currencies"]["200000002"], 0)
        self.assertEqual(a["shenqi"]["details"]["12900101"]["shenjue_id"], 1)
        r = dict(self._call(17232, {"shenqi_id": 12900101, "type": 2, "opt": 2}))
        self.assertIn(50006, r)
        self.assertEqual(player_state.load_player(self.UID)["currencies"]["200000002"], 5000)
        r = dict(self._call(17232, {"shenqi_id": 12900101, "type": 2, "opt": 2}))
        self.assertNotIn(50006, r)
        self.assertEqual(player_state.load_player(self.UID)["currencies"]["200000002"], 5000)

    def test_23_blackhand_stars_require_real_hp_round_death_and_dont_default_race_to_one(self):
        from handlers.pve_handlers import _evaluate_blackhand_stars
        p = {"three_stars_s": [[1], [39, 0.5], [4]]}
        f = {"result": 1, "player_infos": [{"idx": 1, "uid": "p_1001", "hp": "100_100_0"}, {"idx": 2, "uid": "p_1002", "hp": "100_100_0"}]}
        def score(a, b, bout=6):
            return _evaluate_blackhand_stars(p, dict(f, wave_infos=[{"bout": bout, "atk_affect": {"datas": [{"idx": 1, "hp": a}, {"idx": 2, "hp": b}]}}]))
        self.assertEqual(score(100, 100), "0_1_1")
        self.assertEqual(score(51, 51), "0_1_1")
        self.assertEqual(score(50, 50), "0_0_1")
        self.assertEqual(score(0, 100), "0_0_0")
        self.assertEqual(score(100, None), "0_0_0")
        self.assertEqual(_evaluate_blackhand_stars({"three_stars_s": [[1], [5, 2], [39, 0.5]]}, {"result": 1, "player_infos": [{"idx": 1, "uid": "p_1001", "hp": "100_100_0"}], "wave_infos": [{"bout": 2, "atk_affect": {"datas": [{"idx": 1, "hp": 85}]}}]}), "0_1_1")
        self.assertEqual(_evaluate_blackhand_stars({"three_stars_s": [[1], [5, 2], [39, 0.5]]}, {"result": 0, "player_infos": f["player_infos"], "wave_infos": []}), "0_0_0")

    def test_24_blackhand_first_floor_real_win_records_verified_one_not_three(self):
        st = player_state.load_player(self.UID)
        st["pve_reset_date"] = time.strftime("%Y-%m-%d")
        st["jingwu"]["black_hand_ch"] = 1
        st["jingwu"]["black_hand_count"] = 5
        st["jingwu"].pop("black_hand_stars", None)
        st["jingwu"].pop("black_hand_boxes", None)
        st["currencies"]["200000003"] = 0
        player_state.save_player(self.UID, st)
        r = dict(self._call(14206, {"pass": 100101}))
        self.assertEqual(r[34202]["star"], 1)
        self.assertEqual(r[34202]["box"], "10#0;20#0;30#0")
        a = player_state.load_player(self.UID)
        self.assertEqual(a["jingwu"]["black_hand_stars"]["1"]["100101"], "0_0_1")
        self.assertEqual(a["jingwu"]["black_hand_count"], 4)
        claimed = dict(self._call(14205, {"chapter": 1, "key": "10"}))
        self.assertNotIn(50006, claimed)
        self.assertEqual(player_state.load_player(self.UID)["currencies"]["200000003"], 0)

    def test_26_bullring_initial_rank_requires_a_real_win_before_claim(self):
        from types import SimpleNamespace
        from handlers.pvp_handlers import _handle_17911_bullring_get
        sess = SimpleNamespace(uid=self.UID)
        before = copy.deepcopy(player_state.load_player(self.UID))
        self.assertNotIn("claimed_tier", before["bullring"])
        self.assertNotIn("star", before["bullring"])
        start_jade = before["currencies"].get("200000003", 0)
        golden = before["currencies"].get("200000002", 0)
        _handle_17911_bullring_get(sess, b"")
        a = player_state.load_player(self.UID)
        self.assertNotIn("claimed_tier", a["bullring"])
        self.assertEqual(a["currencies"].get("200000003", 0), start_jade)
        self.assertEqual(a["currencies"].get("200000002", 0), golden)
        # A second call with the starting display fallback 1 must also not
        # burn a claim slot after another untracked subsystem added rewards.
        _handle_17911_bullring_get(sess, b"")
        b = player_state.load_player(self.UID)
        self.assertNotIn("claimed_tier", b["bullring"])
        self.assertEqual(a["currencies"], b["currencies"])

    def test_28_bullring_earned_tiers_are_claimed_once_each_not_re_granted_when_exhausted(self):
        from types import SimpleNamespace
        from handlers.pvp_handlers import _handle_17911_bullring_get
        sess = SimpleNamespace(uid=self.UID)
        a = player_state.load_player(self.UID)
        a["bullring"].pop("claim_in_progress", None)
        a["bullring"]["star"] = 2
        a["bullring"].pop("claimed_tier", None)
        a["currencies"]["200000002"] = 5000
        a["currencies"]["200000003"] = 0
        a["currencies"]["200000022"] = 0
        player_state.save_player(self.UID, a)
        _handle_17911_bullring_get(sess, b"")
        b = player_state.load_player(self.UID)
        self.assertEqual(b["bullring"]["claimed_tier"], 1)
        self.assertEqual(b["currencies"]["200000003"], 55)
        _handle_17911_bullring_get(sess, b"")
        c = player_state.load_player(self.UID)
        self.assertEqual(c["bullring"]["claimed_tier"], 2)
        self.assertEqual(c["currencies"]["200000003"], 115)
        frozen = copy.deepcopy(c["currencies"])
        _handle_17911_bullring_get(sess, c)
        self.assertEqual(player_state.load_player(self.UID)["currencies"], frozen)

    def test_25_blackhand_profession_rules_use_selected_actual_battle_roster(self):
        from handlers.pve_handlers import _evaluate_blackhand_stars
        from config_loader import get_table
        # Pure function fixture matching the shape of the battle return: idx,
        # uid, hp; without any stable cid. Own team IDs are selected separately.
        pc = get_table("partnerConfig")
        partners = [{"uid": "p_1", "cid": 12010212}, {"uid": "p_2", "cid": 12010812}, {"uid": "p_3", "cid": 12020212}, {"uid": "p_4", "cid": 12021512}, {"uid": "p_5", "cid": 12020812}]
        f = {"result": 1, "player_infos": [{"idx": 2 + i, "uid": p["uid"], "hp": "100_100_0"} for i, p in enumerate(partners)],
             "wave_infos": [{"bout": 2, "atk_affect": {"datas": [{"idx": 2 + i, "hp": 100} for i in range(len(partners))]}}]}
        def score(typ, n, team=partners):
            return _evaluate_blackhand_stars({"three_stars_s": [[1], [typ, n], [4]]}, f, deployed_partners=team)
        self.assertEqual(score(25, 1), "0_1_1")  # mage >=1
        self.assertEqual(score(25, 2), "0_0_1")
        self.assertEqual(score(12, 2), "0_1_1")  # warrior >=2
        self.assertEqual(score(12, 1), "0_1_1")
        self.assertEqual(score(13, 2), "0_0_1")
        self.assertEqual(score(14, 1), "0_0_1")
        self.assertEqual(score(32, 2), "0_0_1")  # total warriors >2 false
        self.assertEqual(score(21, 3), "0_1_1")  # total warriors <=3 true
        self.assertEqual(score(32, 1), "0_1_1")
        self.assertEqual(score(25, 1, []), "0_0_1")
        self.assertEqual(score(25, 1, partners[:4]), "0_0_1")
        self.assertEqual(score(25, 1, partners + [{"uid": "bench", "cid": 12050410}]), "0_0_1")
        # camp is an existing distinct attribute, not an assertion that all
        # its profiles are 四海. Leave such conditions unsupported for now.
        self.assertEqual(score(8, 1), "0_0_1")

if __name__ == "__main__":
    unittest.main(verbosity=2)
