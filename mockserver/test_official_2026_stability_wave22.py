"""Wave 22 official-2026 secondary-systems, WS reconnect & concurrency soak suite (isolated temp save dir)."""

from __future__ import annotations

import collections
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

MOCK_DIR = Path(__file__).resolve().parent
if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))

import config_loader
import mock_center
import mock_ws
import player_state
import proto_schema
from handlers import (
    guild_social_handlers,
    late_systems_handlers,
    partner_handlers,
    shop_bag_handlers,
    world_init_handlers,
)


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class Wave22SecondarySystemsStabilityTests(unittest.TestCase):
    """Verify Wave 22 exclusive protocols (11801..11819, 10207..10208, 10229..10241), WS reconnect, and cache bounds."""

    def setUp(self) -> None:
        self._real_save_path = MOCK_DIR / "save_shjtest.json"
        self._real_stat = self._real_save_path.stat() if self._real_save_path.exists() else None
        self._tmpdir = tempfile.TemporaryDirectory(prefix="shj_wave22_")
        self._tmp_root = Path(self._tmpdir.name)
        self._save_patch = mock.patch.object(
            player_state,
            "_save_path",
            side_effect=lambda uid: str(self._tmp_root / f"save_{player_state._safe_uid(uid)}.json"),
        )
        self._save_patch.start()
        self.h: dict[int, Any] = {}
        world_init_handlers.register(self.h)
        guild_social_handlers.register(self.h)
        partner_handlers.register(self.h)
        late_systems_handlers.register(self.h)
        shop_bag_handlers.register(self.h)

    def tearDown(self) -> None:
        self._save_patch.stop()
        self._tmpdir.cleanup()
        if self._real_stat is not None and self._real_save_path.exists():
            cur = self._real_save_path.stat()
            self.assertEqual(cur.st_size, self._real_stat.st_size, "save_shjtest.json size changed!")
            self.assertEqual(cur.st_mtime_ns, self._real_stat.st_mtime_ns, "save_shjtest.json mtime changed!")

    def _call(
        self,
        sess: _DummySession,
        req_id: int,
        payload: dict[str, Any] | None = None,
    ) -> list[tuple[str, int, dict[str, Any]]]:
        raw = proto_schema.encode_by_id(req_id, payload or {}) if payload is not None else b""
        return [
            (kind, mid, proto_schema.decode_by_id(mid, body) if body else {})
            for kind, mid, body in self.h[req_id](sess, raw)
        ]

    def test_01_wave22_empty_and_dirty_state_resilience(self) -> None:
        """Cold empty state & dirty/corrupted containers never crash 118xx / 10207..10208 / 10229..10241."""
        uid_clean = "__wave22_cold__"
        st_cold = player_state._build_initial_state(uid_clean)
        st_cold["guild"] = {}
        st_cold["partner_fetters"] = []
        st_cold.pop("car_xuan_skills", None)
        player_state.save_player(uid_clean, st_cold)
        sess_c = _DummySession(uid_clean)

        for mid, payload in (
            (11801, {"msg": 1}),
            (11804, {}),
            (11806, {"force": 0}),
            (11808, {}),
            (11812, {}),
            (11813, {}),
            (11815, {}),
            (11817, {}),
            (10207, {"cid": "1"}),
            (10236, {}),
            (10237, {"uid": ""}),
            (21303, {}),
            (21304, {}),
            (21305, {"typenum": 1}),
            (21307, {}),
            (21308, {"type": 1}),
            (21311, {}),
            (21313, {"type": 1}),
            (17701, {}),
            (17702, {"team_id": 1}),
            (17703, {"chapter": "1", "node": "1"}),
        ):
            pkts = self._call(sess_c, mid, payload)
            self.assertGreaterEqual(len(pkts), 1, f"cold {mid} returned empty")

        # Dirty / malformed save container resilience (Unicode '²', NaN/inf, non-dict/non-list containers)
        uid_dirty = "__wave22_dirty__"
        st_dirty = player_state._build_initial_state(uid_dirty)
        st_dirty["role"] = {"player_id": "100001", "role_name": "脏测试", "level": "²", "vip_level": "²", "head": "²", "first_rolecamp": "²"}
        st_dirty["guild"] = {
            "id": "²",
            "level": "²",
            "active": "²",
            "applied_ids": ["²", "1001"],
            "active_claimed": ["²"],
            "juanx_claimed": ["²"],
            "skills": "not_a_dict",
            "active_tasks": "not_a_dict",
            "member_pos": {"100001": "²"},
        }
        st_dirty["partners"] = []
        st_dirty["partner_haveall"] = [12010212]
        st_dirty["partner_fetters"] = "not_a_list"
        st_dirty["partner_equips"] = "not_a_dict"
        st_dirty["car_xuan_skills"] = "not_a_list"
        st_dirty["car_upgrades"] = "not_a_dict"
        st_dirty["car_purging_pending"] = "not_a_dict"
        st_dirty["car_wish_skills"] = "not_a_dict"
        st_dirty["new_world_sports"] = {
            "last_day": "2020-01-01",
            "bet_coins": "²",
            "bets": "not_a_dict",
            "liked": "not_a_list",
            "claimed_tasks": "not_a_list",
            "barrages": "not_a_list",
        }
        st_dirty["greek_temple"] = "not_a_dict"
        player_state.save_player(uid_dirty, st_dirty)
        sess_d = _DummySession(uid_dirty)

        # Direct helper guard when top-level role/guild/partners/haveall themselves are corrupted types
        self.assertEqual(guild_social_handlers._build_my_family_info({"role": "bad", "guild": "bad", "partners": "bad"}), {})
        self.assertEqual(guild_social_handlers._build_res_myfamily_back({"role": "bad", "guild": "bad"})["hasfamily"], 0)
        self.assertIsInstance(guild_social_handlers._build_res_familyskills({"guild": "bad"}), dict)
        self.assertIn(
            "fetter",
            partner_handlers._fetter_info_payload(
                {"partners": "bad", "partner_haveall": ["²", None, 12010212], "partner_fetters": "bad"},
                "²",
            ),
        )

        for mid, payload in (
            (11801, {"msg": 1}),
            (11804, {}),
            (11806, {"force": 0}),
            (11808, {}),
            (11812, {}),
            (11813, {}),
            (11815, {}),
            (11817, {}),
            (10207, {"cid": "²"}),
            (10236, {}),
            (10237, {"uid": "none"}),
            (21303, {}),
            (21304, {}),
            (21305, {"typenum": 1}),
            (21307, {}),
            (21308, {"type": 1}),
            (21311, {}),
            (21313, {"type": 1}),
            (17701, {}),
            (17702, {"team_id": 1}),
            (17703, {"chapter": "1", "node": "1"}),
        ):
            pkts = self._call(sess_d, mid, payload)
            self.assertGreaterEqual(len(pkts), 1, f"dirty read {mid} failed")

        # Mutating calls sanitize dirty containers instead of crashing
        r_30235 = next(
            d for _, m, d in self._call(sess_d, 10235, {"skill_ids": list(range(301900101, 301900130))})
            if m == 30235
        )
        self.assertEqual(r_30235["suc"], 1)
        self.assertLessEqual(len(player_state.load_player(uid_dirty)["car_xuan_skills"]), 20)
        self.assertEqual(self._call(sess_d, 10240, {"car_same_id": "210013300", "skill_ids": list(range(1, 35))})[0][2]["suc"], 1)
        self.assertLessEqual(len(player_state.load_player(uid_dirty)["car_wish_skills"]["210013300"]), 20)
        self.assertEqual(self._call(sess_d, 11807, {"outype": 1})[0][2]["suc"], 1)

    def test_02_wave22_zero_write_rejections_and_fetter_flow(self) -> None:
        """All rejection paths in 11802/11814/11816/11819/10208 must reject cleanly with zero disk writes."""
        uid = "__wave22_ro_reject__"
        st = player_state._build_initial_state(uid)
        st["currencies"]["200000003"] = 0
        st["currencies"]["200000002"] = 0
        st["currencies"]["200000007"] = 0
        st["guild"] = {"id": 10001, "name": "零写宗", "active": 0, "donate_used": 1, "skills": {"1": 0}}
        st["partner_fetters"] = [10101]
        st["greek_temple"] = {"temple_lv": 30, "temple_chapter": "1", "temple_node": "1", "temple_records": []}
        player_state.save_player(uid, st)
        sess = _DummySession(uid)

        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("Rejected op wrote disk!")):
            self.assertEqual(self._call(sess, 11802, {"guildname": "穷宗"})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 11814, {"awardid": "999"})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 11814, {"awardid": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 11816, {"juanid": "bad"})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 11816, {"juanid": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 11819, {"skilltype": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 10208, {"fetter_id": -5})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 10208, {"fetter_id": 10101})[0][2]["success"], 0)
            # 213xx & 177xx RO / capped paths also perform zero disk writes
            self.assertEqual(self._call(sess, 21304, {})[0][2]["hasmes"], 1)
            self.assertGreaterEqual(len(self._call(sess, 21308, {"type": 1})[0][2]["all_guess"]), 1)
            self.assertEqual(self._call(sess, 21313, {"type": 1})[0][2]["success"], 1)
            self.assertEqual(self._call(sess, 21306, {"playerid": "", "num": 100})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 21306, {"playerid": "nws_rob_2", "num": 999999})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 21312, {"playerid": "100001"})[0][2]["suc"], 0)
            self.assertEqual(self._call(sess, 21313, {"type": 2, "task_id": "999"})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 21315, {"context": "   "})[0][2]["newmes"], "")
            self.assertEqual(self._call(sess, 17704, {"chapter": "1", "node": "1"})[0][2]["props"], "")
            self.assertEqual(self._call(sess, 17705, {"chapter": "1", "node": "1", "dot": "1"})[0][2]["state"], 0)

        # Positive 10207/10208 upgrade against real partnerFetterConfig
        fetter_cfg = config_loader.get_table("partnerFetterConfig") or {}
        if "10102" in fetter_cfg:
            pkts_up = self._call(sess, 10208, {"fetter_id": 10102})
            r30208 = next(d for _, m, d in pkts_up if m == 30208)
            self.assertEqual(r30208["fetter_id"], 10102)
            self.assertEqual(r30208["pre_fetterid"], 10101)
            f_after = player_state.load_player(uid)["partner_fetters"]
            self.assertIn(10102, f_after)
            self.assertNotIn(10101, f_after)

    def test_03_ws_disconnect_reconnect_and_12thread_concurrency_soak(self) -> None:
        """Simulated WS disconnect/reconnect reload + 12-thread Wave 22 concurrency soak + bounded CDN caches."""
        uid = "__wave22_ws_soak__"
        st0 = player_state._build_initial_state(uid)
        st0["currencies"]["200000003"] = 50000
        st0["currencies"]["200000002"] = 5000000
        st0["currencies"]["200000007"] = 100000
        player_state.save_player(uid, st0)

        # Phase A: Connect session 1, mutate guild & car skills, then simulate disconnect + reconnect session 2
        self.assertEqual(mock_ws._resolve_uid(uid), uid)
        sess1 = _DummySession(uid)
        self.assertEqual(self._call(sess1, 11802, {"guildname": "重连宗", "declaration": "稳定"})[0][2]["success"], 1)
        self._call(sess1, 10235, {"skill_ids": [301900105, 301900106]})

        # Drop session 1 and reload on reconnect session 2
        del sess1
        sess2 = _DummySession(uid)
        reloaded_fam = self._call(sess2, 11804, {})[0][2]
        self.assertEqual(reloaded_fam["hasfamily"], 1)
        self.assertEqual(reloaded_fam["myfamilys"]["guildname"], "重连宗")
        self.assertEqual(self._call(sess2, 10236, {})[0][2]["skill_ids"], [301900105, 301900106])

        # Phase B: 12-thread concurrency across 11816 daily donate, 11818 skill up, 10235 car skill, 10207/11801 reads
        barrier = threading.Barrier(12)
        errors: list[BaseException] = []
        don_sux: list[int] = []
        lock = threading.Lock()

        def _worker(tid: int) -> None:
            try:
                wsess = _DummySession(uid)
                barrier.wait(timeout=10)
                if tid < 4:
                    pkts = self._call(wsess, 11816, {"juanid": "1"})
                    s = int(next(d["suc"] for _, m, d in pkts if m == 31816))
                    with lock:
                        don_sux.append(s)
                elif tid < 8:
                    for i in range(5):
                        self._call(wsess, 10235, {"skill_ids": [301900101 + j for j in range(1, 25)]})
                        self._call(wsess, 11801, {"msg": 1})
                        self._call(wsess, 10207, {"cid": str((i % 5) + 1)})
                else:
                    for _ in range(5):
                        self._call(wsess, 11818, {"skillid": "attribute_1", "skilltype": "1"})
                        self._call(wsess, 10236, {})
            except BaseException as exc:  # pragma: no cover
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=_worker, args=(i,), daemon=True) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
            self.assertFalse(t.is_alive(), "Deadlock in Wave 22 concurrency soak!")

        self.assertEqual(errors, [], f"Concurrent Wave 22 errors: {errors!r}")
        self.assertEqual(sum(don_sux), 1, f"11816 daily donate leaked: {don_sux}")

        with Path(player_state._save_path(uid)).open("r", encoding="utf-8") as fh:
            final_st = json.load(fh)
        self.assertEqual(int((final_st.get("guild") or {}).get("donate_used", 0)), 1)
        self.assertLessEqual(len((final_st.get("guild") or {}).get("logs") or []), 40)
        self.assertLessEqual(len(final_st.get("car_xuan_skills") or []), 20)

        # Phase C: CDN cache bound check
        with mock_center._CDN_LOCK_GUARD:
            self.assertEqual(mock_center._CDN_CACHE_MAX, 4096)
            self.assertLessEqual(len(mock_center._CDN_PATH_LOCKS), mock_center._CDN_CACHE_MAX)
            self.assertLessEqual(len(mock_center._CDN_MISS_CACHE), mock_center._CDN_CACHE_MAX)
            self.assertLessEqual(len(mock_center._CDN_MISS_ORDER), mock_center._CDN_CACHE_MAX)


if __name__ == "__main__":
    unittest.main()
