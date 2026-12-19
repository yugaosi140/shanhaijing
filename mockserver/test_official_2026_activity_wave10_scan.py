"""2026 Wave 10 full activityConfig robustness scan (all non-placeholder rows).

Runs 11102, 11143, _get_activity_recharge_pack_index, and _extract_activity_rewards
strictly in-memory with ``persist=False`` and an isolated test UID;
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
from handlers import mail_welfare_handlers as mw
from handlers import world_init_handlers as wh


def _is_non_placeholder_row(variant: dict) -> bool:
    return bool(
        variant
        and any(
            variant.get(k)
            for k in ("name", "label", "award", "recharge_grade", "boss", "group_buy", "sign_day", "price")
        )
    )


class Official2026Wave10ScanTests(unittest.TestCase):
    TEST_UID = "__activity_wave10_scan__"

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

    def test_01_scan_all_activity_config_rows_11102_and_11143_zero_exceptions(self) -> None:
        ac = config_loader.get_table("activityConfig") or {}
        scanned = 0
        errors: list[tuple[str, int, str, str]] = []
        empty_11102: list[int] = []
        empty_11143: list[int] = []

        for k in sorted((x for x in ac.keys() if str(x).isdigit()), key=int):
            row = ac.get(k)
            if not isinstance(row, dict):
                continue
            variant = config_loader.get_activity_variant(row)
            if not _is_non_placeholder_row(variant):
                continue
            aid = int(k)
            name = str(variant.get("name") or "")
            scanned += 1

            try:
                pkts_102 = wh._handle_11102_single_activity_info(
                    self.sess,
                    proto_schema.encode_by_id(11102, {"id": aid, "main_id": aid, "params": "0"}),
                )
                dec_102 = [proto_schema.decode_by_id(mid, body) for _k, mid, body in pkts_102 if mid == 31102]
                if not dec_102 or not dec_102[0].get("infos"):
                    empty_11102.append(aid)
            except Exception as exc:  # noqa: BLE001
                errors.append(("11102", aid, name, f"{type(exc).__name__}: {exc}"))

            try:
                pkts_143 = mw._handle_11143_activity_info(
                    self.sess,
                    proto_schema.encode_by_id(11143, {"id": aid, "main_id": aid, "params": 0}),
                )
                dec_143 = [proto_schema.decode_by_id(mid, body) for _k, mid, body in pkts_143 if mid == 31143]
                if not dec_143 or not dec_143[0].get("infos"):
                    empty_11143.append(aid)
            except Exception as exc:  # noqa: BLE001
                errors.append(("11143", aid, name, f"{type(exc).__name__}: {exc}"))

        self.assertGreaterEqual(scanned, 3000)
        self.assertEqual(errors, [], f"Activity scan raised {len(errors)} error(s): {errors[:10]}")
        self.assertEqual(empty_11102, [], f"Empty 31102 infos for: {empty_11102[:20]}")
        self.assertEqual(empty_11143, [], f"Empty 31143 infos for: {empty_11143[:20]}")

    def test_02_scan_all_activity_recharge_pack_index_and_extract_rewards(self) -> None:
        pack_idx = mw._get_activity_recharge_pack_index()
        self.assertGreater(len(pack_idx), 100)

        ac = config_loader.get_table("activityConfig") or {}
        extract_errors: list[tuple[int, str]] = []
        for k in sorted((x for x in ac.keys() if str(x).isdigit()), key=int):
            row = ac.get(k)
            if not isinstance(row, dict):
                continue
            variant = config_loader.get_activity_variant(row)
            if not _is_non_placeholder_row(variant):
                continue
            aid = int(k)
            try:
                rewards = mw._extract_activity_rewards(aid, [{"key": "get", "value": "1"}])
                self.assertIsInstance(rewards, list)
            except Exception as exc:  # noqa: BLE001
                extract_errors.append((aid, f"{type(exc).__name__}: {exc}"))

        self.assertEqual(extract_errors, [], f"_extract_activity_rewards failed: {extract_errors[:10]}")

    def test_03_scan_infos_shape_and_generic_fallback_coverage(self) -> None:
        ac = config_loader.get_table("activityConfig") or {}
        invalid_kv: list[tuple[str, int, object]] = []
        fallback_prefixes: dict[int, int] = {}
        specialized_count = 0

        for k in sorted((x for x in ac.keys() if str(x).isdigit()), key=int):
            row = ac.get(k)
            if not isinstance(row, dict):
                continue
            variant = config_loader.get_activity_variant(row)
            if not _is_non_placeholder_row(variant):
                continue
            aid = int(k)

            for req_mid, fn, req_pl, res_mid in (
                (11102, wh._handle_11102_single_activity_info, {"id": aid, "main_id": aid, "params": "0"}, 31102),
                (11143, mw._handle_11143_activity_info, {"id": aid, "main_id": aid, "params": 0}, 31143),
            ):
                pkts = fn(self.sess, proto_schema.encode_by_id(req_mid, req_pl))
                decs = [proto_schema.decode_by_id(mid, body) for _k, mid, body in pkts if mid == res_mid]
                self.assertEqual(len(decs), 1, f"{req_mid} did not return {res_mid} for {aid}")
                infos = decs[0].get("infos") or []
                self.assertGreater(len(infos), 0, f"{res_mid} empty infos for {aid}")
                for kv in infos:
                    if not isinstance(kv, dict) or not str(kv.get("key", "")).strip() or not isinstance(kv.get("value"), str):
                        invalid_kv.append((str(req_mid), aid, kv))
                if req_mid == 11102:
                    pairs = [(x["key"], x["value"]) for x in infos]
                    if pairs == [("day", "7"), ("claimed", "")]:
                        pfx = aid // 10000
                        fallback_prefixes[pfx] = fallback_prefixes.get(pfx, 0) + 1
                    else:
                        specialized_count += 1

        self.assertEqual(invalid_kv, [], f"Invalid info kv pairs: {invalid_kv[:10]}")
        self.assertGreater(specialized_count, 1500)
        self.assertGreater(len(fallback_prefixes), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
