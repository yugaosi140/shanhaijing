"""Wave 20 official-2026 stability & concurrency regression suite (isolated temp save dir)."""

from __future__ import annotations

import collections
import datetime as _dt
import json
import os
import sys
import tempfile
import threading
import time as _t
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

MOCK_DIR = Path(__file__).resolve().parent
if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))

import battle_engine
import config_loader
import mock_center
import player_state
import proto_schema
from handlers import (
    guild_social_handlers,
    mail_welfare_handlers,
    recruit_handlers,
    shop_bag_handlers,
    world_init_handlers,
)


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class Wave20StabilityTests(unittest.TestCase):
    """Verify 16-thread concurrency safety, 31-day save bloat guards, and bounded mock_center caches."""

    def setUp(self) -> None:
        self._real_save_path = MOCK_DIR / "save_shjtest.json"
        self._real_stat = self._real_save_path.stat() if self._real_save_path.exists() else None
        self._tmpdir = tempfile.TemporaryDirectory(prefix="shj_wave20_")
        self._tmp_root = Path(self._tmpdir.name)
        self._save_patch = mock.patch.object(
            player_state,
            "_save_path",
            side_effect=lambda uid: str(self._tmp_root / f"save_{player_state._safe_uid(uid)}.json"),
        )
        self._save_patch.start()
        self.h: dict[int, Any] = {}
        shop_bag_handlers.register(self.h)
        recruit_handlers.register(self.h)
        mail_welfare_handlers.register(self.h)
        guild_social_handlers.register(self.h)
        world_init_handlers.register(self.h)

    def tearDown(self) -> None:
        self._save_patch.stop()
        self._tmpdir.cleanup()
        if self._real_stat is not None and self._real_save_path.exists():
            cur = self._real_save_path.stat()
            self.assertEqual(cur.st_size, self._real_stat.st_size, "save_shjtest.json size changed!")
            self.assertEqual(cur.st_mtime_ns, self._real_stat.st_mtime_ns, "save_shjtest.json mtime changed!")

    def _call(self, sess: _DummySession, req_id: int, payload: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
        raw = proto_schema.encode_by_id(req_id, payload or {}) if payload is not None else b""
        return [
            (kind, mid, proto_schema.decode_by_id(mid, body) if body else {})
            for kind, mid, body in self.h[req_id](sess, raw)
        ]

    def test_01_16_thread_concurrency_mutate_and_handlers(self) -> None:
        """16-thread interleaved mutate_player + 11402/10602/11103 stress: 0 deadlocks, 0 JSON errors, 0 double-spend."""
        uid = "__wave20_conc_16t__"
        sess = _DummySession(uid)
        now_ts = int(_t.time())
        st0 = player_state._build_initial_state(uid)
        st0["currencies"]["200000003"] = 2200
        st0["currencies"]["200000002"] = 100000
        player_state.add_item(st0, 203000002, count=8)
        st0["recruit"] = {
            "first_pool1_done": True,
            "free_ts": {"1": now_ts + 86400, "2": now_ts + 86400, "4": now_ts + 86400},
            "points": 0,
            "total_pulls": 0,
            "records": [],
        }
        st0["seven_day"] = {
            "day": 1,
            "claimed": [],
            "active_claimed": [],
            "sign_days": 1,
            "sign_claimed": [],
            "seven_sign_claimed": [],
        }
        st0["wave20_tick"] = 0
        player_state.save_player(uid, st0)

        init_gold = int(st0["currencies"]["200000002"])
        init_jade = int(st0["currencies"]["200000003"])
        init_eggs = int(player_state.get_item_count(st0, 203000002))

        barrier = threading.Barrier(16)
        errors: list[BaseException] = []
        results_11402: list[int] = []
        results_10602: list[int] = []
        results_11103: list[int] = []
        award_11103_jade: list[int] = []
        res_lock = threading.Lock()

        def _worker(tid: int) -> None:
            try:
                barrier.wait(timeout=10)
                if tid < 4:
                    # 4 threads x 3 = 12 attempts vs 1010010 limit=5 (cost 60 jade each)
                    for _ in range(3):
                        pkts = self._call(sess, 11402, {"id": 1010010, "num": 1, "type": 1})
                        suc = int(next(d["success"] for _, m, d in pkts if m == 31402))
                        with res_lock:
                            results_11402.append(suc)
                elif tid < 8:
                    # 4 threads x 2 = 8 recruit pulls on pool 1 (egg-backed)
                    for _ in range(2):
                        pkts = self._call(sess, 10602, {"type": 1, "num": 1})
                        r30602 = next(d for _, m, d in pkts if m == 30602)
                        with res_lock:
                            results_10602.append(len(r30602.get("result_list") or []))
                elif tid < 12:
                    # 4 threads x 2 = 8 concurrent one-time activity claims (at most 1 may succeed)
                    for _ in range(2):
                        pkts = self._call(
                            sess,
                            11103,
                            {"id": 9000301, "infos": [{"key": "get", "value": "10101"}], "main_id": 9000300},
                        )
                        suc = int(next(d["success"] for _, m, d in pkts if m == 31103))
                        gained = sum(
                            int(ent.get("value", 0) or 0)
                            for _, m, d in pkts
                            if m == 50006
                            for ent in (d.get("cid_list") or [])
                            if str(ent.get("key", "")) == "200000003"
                        )
                        with res_lock:
                            results_11103.append(suc)
                            if suc == 1:
                                award_11103_jade.append(gained)
                else:
                    # 4 threads x 5 = 20 interleaved mutate_player increments
                    for _ in range(5):
                        def _bump(s: dict[str, Any]) -> None:
                            s["wave20_tick"] = int(s.get("wave20_tick", 0) or 0) + 1
                            player_state.modify_currency(s, 200000002, 10)

                        player_state.mutate_player(uid, _bump)
            except BaseException as exc:  # pragma: no cover - captured for assertion
                with res_lock:
                    errors.append(exc)

        threads = [threading.Thread(target=_worker, args=(i,), daemon=True) for i in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
            self.assertFalse(t.is_alive(), "Deadlock detected in 16-thread stress worker!")

        self.assertEqual(errors, [], f"Concurrent errors: {errors!r}")

        # Verify on-disk JSON integrity (0 JSONDecodeError) and exact economy invariants
        save_file = Path(player_state._save_path(uid))
        with save_file.open("r", encoding="utf-8") as fh:
            raw_disk = json.load(fh)

        final_jade = int(raw_disk["currencies"]["200000003"])
        final_gold = int(raw_disk["currencies"]["200000002"])
        final_eggs = int(player_state.get_item_count(raw_disk, 203000002))
        bought_1010010 = int(((raw_disk.get("shop") or {}).get("bought") or {}).get("1010010", 0))

        self.assertGreaterEqual(final_jade, 0)
        self.assertGreaterEqual(final_gold, 0)
        self.assertGreaterEqual(final_eggs, 0)
        self.assertEqual(bought_1010010, 5)
        self.assertEqual(sum(results_11402), 5, f"11402 oversold limit=5: {results_11402}")
        self.assertEqual(sum(results_11103), 1, f"11103 duplicate claim leaked: {results_11103}")
        self.assertEqual(sum(results_10602), 8)
        # Verify 50006 jade grant matches exact on-disk net jade balance delta
        self.assertEqual(len(award_11103_jade), 1)
        aw_10101_jade = award_11103_jade[0]
        self.assertEqual(init_eggs - final_eggs, 8)
        self.assertEqual(init_jade - final_jade, 5 * 60 - aw_10101_jade)
        self.assertEqual(int(raw_disk.get("wave20_tick", 0)), 20)
        self.assertEqual(final_gold, init_gold + 20 * 10)
        self.assertEqual(int((raw_disk.get("recruit") or {}).get("total_pulls", 0)), 8)

    def test_02_31day_save_bloat_and_list_caps(self) -> None:
        """31-day continuous progression across shop/chat/guild/mail/battle_videos stays bounded and persist=False writes nothing."""
        uid = "__wave20_31day__"
        ro_uid = "__wave20_ro_persist_false__"
        sess = _DummySession(uid)

        st0 = player_state._build_initial_state(uid)
        st0["currencies"]["200000003"] = 500000
        st0["currencies"]["200000002"] = 5000000
        player_state.add_item(st0, 203005202, count=50000)
        player_state.save_player(uid, st0)

        # Ensure a guild exists so 11816 / 11820 / 11827 / guild chat run cleanly
        self._call(sess, 11802, {"guildname": "稳定宗", "declaration": "波次二十"})

        start_date = _dt.date(2026, 12, 8)
        real_date = _dt.date
        real_localtime = _t.localtime
        real_strftime = _t.strftime
        cur_dt = [start_date]

        class _FakeDate(real_date):
            @classmethod
            def today(cls) -> _dt.date:
                return cur_dt[0]

        def _fake_time() -> float:
            d = cur_dt[0]
            return float(int(_dt.datetime(d.year, d.month, d.day, 12, 0, 0).timestamp()))

        def _fake_localtime(secs: float | None = None) -> _t.struct_time:
            return cur_dt[0].timetuple() if secs is None else real_localtime(secs)

        def _fake_strftime(fmt: str, t: Any = None) -> str:
            return real_strftime(fmt, cur_dt[0].timetuple()) if t is None else real_strftime(fmt, t)

        with (
            mock.patch("datetime.date", _FakeDate),
            mock.patch("time.time", side_effect=_fake_time),
            mock.patch("time.localtime", side_effect=_fake_localtime),
            mock.patch("time.strftime", side_effect=_fake_strftime),
        ):
            for day_idx in range(1, 32):
                cur_dt[0] = start_date + _dt.timedelta(days=day_idx - 1)
                self._call(sess, 11401, {"msg": 1, "shop_id": ""})
                self._call(sess, 11402, {"id": 1010010, "num": 1, "type": 1})
                # Generate chat & private history > cap (3 msgs/day * 31 = 93 > 50 cap)
                for j in range(3):
                    self._call(sess, 11303, {"type": 1, "content": f"d{day_idx}_w{j}"})
                    self._call(sess, 11303, {"type": 2, "content": f"d{day_idx}_g{j}"})
                    self._call(sess, 11306, {"to_pid": "npc_100002", "content": f"d{day_idx}_p{j}"})
                # Generate mail/battle_videos > 20 cap across 31 days
                def _append_video(s: dict[str, Any]) -> None:
                    battle_engine.record_battle_video(
                        s,
                        {"hurt_list": [], "wave_infos": [], "result": 1, "hurt_value": day_idx},
                    )
                player_state.mutate_player(uid, _append_video)
                self._call(sess, 11816, {"id": 1})

        # Verify persist=False applies resets in-memory only without touching disk
        st_ro = player_state._build_initial_state(ro_uid)
        st_ro.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
        player_state.save_player(ro_uid, st_ro)
        ro_path = Path(player_state._save_path(ro_uid))
        ro_bytes_before = ro_path.read_bytes()
        ro_loaded = player_state.load_player_with_resets(ro_uid, persist=False)
        self.assertNotEqual((ro_loaded.get("welfare") or {}).get("last_reset_day"), "2020-01-01")
        self.assertEqual(ro_path.read_bytes(), ro_bytes_before, "persist=False mutated disk save!")

        save_file = Path(player_state._save_path(uid))
        with save_file.open("r", encoding="utf-8") as fh:
            final_state = json.load(fh)

        self.assertLessEqual(len((final_state.get("chat") or {}).get("world") or []), 50)
        self.assertLessEqual(len((final_state.get("chat") or {}).get("guild") or []), 50)
        self.assertLessEqual(len(((final_state.get("chat") or {}).get("private") or {}).get("npc_100002") or []), 50)
        self.assertLessEqual(len((final_state.get("guild") or {}).get("logs") or []), 40)
        self.assertLessEqual(len((final_state.get("guild") or {}).get("redbag_pool") or []), 30)
        self.assertLessEqual(len(final_state.get("battle_videos") or {}), 20)
        self.assertLess((save_file.stat().st_size), 512 * 1024, f"Save bloated to {save_file.stat().st_size}B")

    def test_03_16_thread_mock_center_cdn_cache_bounds(self) -> None:
        """16 threads hammering >8000 keys must keep mock_center CDN lock/miss caches <= 4096."""
        with mock_center._CDN_LOCK_GUARD:
            saved_locks = dict(mock_center._CDN_PATH_LOCKS)
            saved_miss_cache = set(mock_center._CDN_MISS_CACHE)
            saved_miss_order = collections.deque(mock_center._CDN_MISS_ORDER)
            mock_center._CDN_PATH_LOCKS.clear()
            mock_center._CDN_MISS_CACHE.clear()
            mock_center._CDN_MISS_ORDER.clear()

        try:
            barrier = threading.Barrier(16)
            errors: list[BaseException] = []
            err_lock = threading.Lock()

            def _cdn_worker(tid: int) -> None:
                try:
                    barrier.wait(timeout=10)
                    for i in range(600):
                        path = f"/wave20_res/{tid}_{i}.png"
                        lk = mock_center._get_cdn_path_lock(path)
                        with lk:
                            mock_center._record_cdn_miss(path)
                            _ = mock_center._is_cdn_miss(path)
                except BaseException as exc:  # pragma: no cover
                    with err_lock:
                        errors.append(exc)

            threads = [threading.Thread(target=_cdn_worker, args=(t,), daemon=True) for t in range(16)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)
                self.assertFalse(t.is_alive(), "Deadlock detected in mock_center CDN cache worker!")

            self.assertEqual(errors, [], f"CDN cache stress errors: {errors!r}")
            with mock_center._CDN_LOCK_GUARD:
                self.assertEqual(mock_center._CDN_CACHE_MAX, 4096)
                self.assertLessEqual(len(mock_center._CDN_PATH_LOCKS), mock_center._CDN_CACHE_MAX)
                self.assertLessEqual(len(mock_center._CDN_MISS_CACHE), mock_center._CDN_CACHE_MAX)
                self.assertLessEqual(len(mock_center._CDN_MISS_ORDER), mock_center._CDN_CACHE_MAX)
                self.assertEqual(set(mock_center._CDN_MISS_ORDER), mock_center._CDN_MISS_CACHE)
        finally:
            with mock_center._CDN_LOCK_GUARD:
                mock_center._CDN_PATH_LOCKS.clear()
                mock_center._CDN_PATH_LOCKS.update(saved_locks)
                mock_center._CDN_MISS_CACHE.clear()
                mock_center._CDN_MISS_CACHE.update(saved_miss_cache)
                mock_center._CDN_MISS_ORDER.clear()
                mock_center._CDN_MISS_ORDER.extend(saved_miss_order)


if __name__ == "__main__":
    unittest.main()
