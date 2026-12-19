"""Zero-dependency Protobuf wire-format encoder/decoder matching proto_7e2aef26.proto."""

from __future__ import annotations

import struct
from typing import Any


# ---------- Low-level protobuf wire primitives ----------

def varint(n: int) -> bytes:
    """Encode signed/unsigned integer as protobuf varint (64-bit two's complement for negatives)."""
    val = int(n)
    if val < 0:
        val &= 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        out.append(b | 0x80 if val else b)
        if not val:
            return bytes(out)


def f_int(field_num: int, v: int) -> bytes:
    """Encode an int32/varint field."""
    return varint((field_num << 3) | 0) + varint(int(v))


def f_str(field_num: int, v: str) -> bytes:
    """Encode a UTF-8 string field."""
    raw = str(v).encode("utf-8")
    return varint((field_num << 3) | 2) + varint(len(raw)) + raw


def f_msg(field_num: int, body: bytes) -> bytes:
    """Encode a length-delimited embedded message or bytes field."""
    return varint((field_num << 3) | 2) + varint(len(body)) + body


def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    shift = 0
    result = 0
    length = len(data)
    while pos < length:
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
        if shift > 70:
            raise ValueError("Truncated or malformed varint")
    raise ValueError("Unexpected EOF while reading varint")


def _signed_int(val: int) -> int:
    if val >= (1 << 63):
        return val - (1 << 64)
    return val


def decode_fields(data: bytes) -> list[tuple[int, int, Any]]:
    """Decode protobuf wire bytes into [(field_num, wire_type, value), ...]."""
    fields: list[tuple[int, int, Any]] = []
    pos = 0
    length = len(data)
    while pos < length:
        tag, pos = _read_varint(data, pos)
        field_num = tag >> 3
        wire_type = tag & 0x07
        if wire_type == 0:
            val, pos = _read_varint(data, pos)
            fields.append((field_num, wire_type, _signed_int(val)))
        elif wire_type == 1:
            if pos + 8 > length:
                raise ValueError("Unexpected EOF reading 64-bit field")
            val = struct.unpack_from("<Q", data, pos)[0]
            pos += 8
            fields.append((field_num, wire_type, val))
        elif wire_type == 2:
            size, pos = _read_varint(data, pos)
            if pos + size > length:
                raise ValueError("Unexpected EOF reading length-delimited field")
            fields.append((field_num, wire_type, data[pos : pos + size]))
            pos += size
        elif wire_type == 5:
            if pos + 4 > length:
                raise ValueError("Unexpected EOF reading 32-bit field")
            val = struct.unpack_from("<I", data, pos)[0]
            pos += 4
            fields.append((field_num, wire_type, val))
        else:
            raise ValueError(f"Unsupported wire type {wire_type} at field {field_num}")
    return fields


def _fields_dict(data: bytes) -> dict[int, list[Any]]:
    out: dict[int, list[Any]] = {}
    for fnum, _wtype, val in decode_fields(data):
        out.setdefault(fnum, []).append(val)
    return out


def _encode_kv(key: str, value: int) -> bytes:
    return f_str(1, key) + f_int(2, int(value))


def _encode_kvs(key: str, value: Any) -> bytes:
    return f_str(1, key) + f_str(2, str(value))


def _encode_form_info(form_id: int, form_list: Any, combat: int = 0, jialiid: int = 0) -> bytes:
    parts = [f_int(1, form_id)]
    if isinstance(form_list, dict):
        entries = form_list.items()
    else:
        entries = form_list or []
    for entry in entries:
        if isinstance(entry, dict):
            k = str(entry.get("key", ""))
            v = str(entry.get("value", ""))
        else:
            k = str(entry[0])
            v = str(entry[1])
        parts.append(f_msg(2, _encode_kvs(k, v)))
    parts.append(f_int(3, combat))
    parts.append(f_int(4, jialiid))
    return b"".join(parts)


# ---------- Response encoders ----------

def encode_res_login(state: dict[str, Any]) -> bytes:
    """Encode Res_Login (30001)."""
    role = state.get("role", {})
    player_id = str(role.get("player_id", "100001"))
    role_name = str(role.get("role_name", "本地道君"))
    return (
        f_str(1, player_id)
        + f_str(2, role_name)
        + f_int(3, int(role.get("player_old", 0)))
        + f_int(4, int(role.get("can_enter", 1)))
        + f_int(5, int(role.get("main_bg", 0)))
        + f_int(6, int(role.get("auto_role", 0)))
    )


def encode_res_create_role(success: int = 1) -> bytes:
    """Encode Res_Create_Role (30003)."""
    return f_int(1, success)


def encode_res_heartbeat(success: int = 1) -> bytes:
    """Encode Res_Heartbeat (30004)."""
    return f_int(1, success)


def encode_res_update_role_info(kv_pairs: list[tuple[str, Any]] | dict[str, Any]) -> bytes:
    """Encode Res_Update_Role_Info (50002)."""
    items = kv_pairs.items() if isinstance(kv_pairs, dict) else kv_pairs
    return b"".join(f_msg(1, _encode_kvs(str(k), v)) for k, v in items)


def encode_res_bag_info(items: list[dict[str, Any]], bag_type: int = 1) -> bytes:
    """Encode Res_Bag_Info (50003)."""
    out = bytearray()
    for item in items or []:
        cid = int(item.get("cid", 0))
        itype = item.get("type")
        if itype is None:
            itype = 4 if str(cid).startswith(("205", "207")) else bag_type
        entry = (
            f_int(1, int(item.get("action", 0)))
            + f_str(2, str(item.get("uid", f"item_{cid}")))
            + f_int(3, cid)
            + f_int(4, int(item.get("count", 1)))
            + f_int(5, int(item.get("level", 1)))
            + f_int(7, int(itype))
        )
        out.extend(f_msg(1, entry))
    out.extend(f_int(2, bag_type))
    return bytes(out)


def encode_res_partner_list(partners: list[dict[str, Any]]) -> bytes:
    """Encode Res_Partner_List (50004)."""
    out = bytearray()
    for p in partners or []:
        entry = (
            f_int(1, int(p.get("action", 0)))
            + f_str(2, str(p["uid"]))
            + f_str(3, str(p["cid"]))
            + f_int(4, int(p.get("level", 1)))
            + f_int(5, int(p.get("star", 1)))
            + f_int(6, int(p.get("is_task", 0)))
            + f_int(7, int(p.get("is_team", 0)))
            + f_int(8, int(p.get("power", 0)))
            + f_int(9, int(p.get("is_lock", 0)))
            + f_str(10, str(p.get("carry", "")))
            + f_int(20, int(p.get("qual", 12)))
        )
        out.extend(f_msg(1, entry))
    return bytes(out)


def encode_res_team_list(
    team_id: int,
    form_id: int,
    form_list: Any,
    combat: int,
    jialiid: int = 0,
) -> bytes:
    """Encode Res_Team_List (50005)."""
    return f_int(1, team_id) + f_msg(2, _encode_form_info(form_id, form_list, combat, jialiid))


def encode_res_award(awards: Any, award_type: int = 1) -> bytes:
    """Encode Res_Award (50006)."""
    out = bytearray()
    for entry in awards or []:
        if isinstance(entry, dict):
            cid = str(entry.get("cid", entry.get("key", "")))
            count = str(entry.get("count", entry.get("value", 0)))
        else:
            cid = str(entry[0])
            count = str(entry[1])
        out.extend(f_msg(1, _encode_kvs(cid, count)))
    out.extend(f_int(2, award_type))
    return bytes(out)


def encode_res_strike_info(
    safe_time: int = 3600,
    online_time: int = 600,
    online_get: list[tuple[str | int, int]] | dict[str, int] | None = None,
    level_award: int = 0,
) -> bytes:
    """Encode Res_Strike_Info (30501)."""
    out = bytearray()
    out.extend(f_int(1, safe_time))
    out.extend(f_int(2, online_time))
    if online_get:
        pairs = online_get.items() if isinstance(online_get, dict) else online_get
        for k, v in pairs:
            if isinstance(k, dict):
                out.extend(f_msg(3, _encode_kv(str(k["key"]), int(k["value"]))))
            else:
                out.extend(f_msg(3, _encode_kv(str(k), int(v))))
    out.extend(f_int(4, level_award))
    return bytes(out)


def encode_res_team_change(team_id: int) -> bytes:
    """Encode Res_Team_Change (30402)."""
    return f_int(1, team_id)


def encode_res_fight_config(fight_id: str | int, cfg_json: str = "{}", req_type: int = 1) -> bytes:
    """Encode Res_Fight_Config (31574)."""
    return f_msg(1, _encode_kvs(str(fight_id), cfg_json)) + f_int(2, req_type)


def _encode_fight_player(p: dict[str, Any]) -> bytes:
    out = bytearray()
    out.extend(f_int(1, int(p["idx"])))
    out.extend(f_int(2, int(p["cid"])))
    out.extend(f_str(3, str(p["hp"])))
    out.extend(f_str(4, str(p["carry"])))
    out.extend(f_int(5, int(p["level"])))
    if "sp" in p:
        out.extend(f_int(6, int(p["sp"])))
    if p.get("uid") is not None:
        out.extend(f_str(7, str(p["uid"])))
    if p.get("scale") is not None:
        out.extend(f_str(8, str(p["scale"])))
    if p.get("xl_skills") is not None:
        out.extend(f_str(9, str(p["xl_skills"])))
    if "is_by" in p:
        out.extend(f_int(10, int(p["is_by"])))
    if p.get("link_id"):
        out.extend(f_str(11, str(p["link_id"])))
    if "jh_lv" in p:
        out.extend(f_int(12, int(p["jh_lv"])))
    if p.get("act_def_spe"):
        out.extend(f_str(13, str(p["act_def_spe"])))
    if p.get("awaken") is not None:
        out.extend(f_str(14, str(p["awaken"])))
    if "fashion_code" in p:
        out.extend(f_int(15, int(p["fashion_code"])))
    return bytes(out)


def _encode_affect_data(d: dict[str, Any]) -> bytes:
    out = bytearray()
    out.extend(f_int(1, int(d["idx"])))
    if d.get("hurt") is not None:
        out.extend(f_str(2, str(d["hurt"])))
    for b in d.get("buffs") or []:
        out.extend(f_str(3, str(b)))
    out.extend(f_int(4, int(d.get("atk", 1))))
    if d.get("hp") is not None:
        out.extend(f_int(5, int(d["hp"])))
    return bytes(out)


def _encode_affect_info(a: dict[str, Any]) -> bytes:
    out = bytearray()
    out.extend(f_int(1, int(a["skill_id"])))
    for d in a.get("datas") or []:
        out.extend(f_msg(2, _encode_affect_data(d)))
    out.extend(f_int(3, int(a["idx"])))
    for ext in a.get("ext") or []:
        out.extend(f_str(4, str(ext)))
    return bytes(out)


def _encode_bout_info(w: dict[str, Any]) -> bytes:
    out = bytearray()
    out.extend(f_int(1, int(w["bout"])))
    if w.get("atk_affect"):
        out.extend(f_msg(2, _encode_affect_info(w["atk_affect"])))
    for ea in w.get("enemy_affects") or []:
        out.extend(f_msg(3, _encode_affect_info(ea)))
    for b in w.get("buffs") or []:
        out.extend(f_str(4, str(b)))
    if "sp" in w:
        out.extend(f_int(5, int(w["sp"])))
    if w.get("help_affect"):
        out.extend(f_msg(6, _encode_affect_info(w["help_affect"])))
    return bytes(out)


def encode_res_fight_info(fight_dict: dict[str, Any]) -> bytes:
    """Encode Res_Fight_Info (50001) including all nested battle structures."""
    out = bytearray()
    out.extend(f_int(1, int(fight_dict["id"])))
    out.extend(f_int(2, int(fight_dict.get("batch", 0))))
    out.extend(f_str(3, str(fight_dict["lname"])))
    out.extend(f_str(4, str(fight_dict["rname"])))
    out.extend(f_int(5, int(fight_dict["result"])))

    for aw in fight_dict.get("award") or []:
        if isinstance(aw, dict):
            out.extend(f_msg(6, _encode_kv(str(aw["key"]), int(aw["value"]))))
        else:
            out.extend(f_msg(6, _encode_kv(str(aw[0]), int(aw[1]))))

    for ex in fight_dict.get("ext") or []:
        if isinstance(ex, dict):
            out.extend(f_msg(7, _encode_kvs(str(ex["key"]), ex["value"])))
        else:
            out.extend(f_msg(7, _encode_kvs(str(ex[0]), ex[1])))

    for p in fight_dict.get("player_infos") or []:
        out.extend(f_msg(8, _encode_fight_player(p)))

    for w in fight_dict.get("wave_infos") or []:
        out.extend(f_msg(9, _encode_bout_info(w)))

    out.extend(f_str(10, str(fight_dict.get("uid", "1"))))
    out.extend(f_int(11, int(fight_dict.get("is_video", 0))))

    for ab in fight_dict.get("after_buffs") or []:
        out.extend(f_str(12, str(ab)))

    for hv in fight_dict.get("hurt_value") or []:
        if isinstance(hv, dict):
            out.extend(f_msg(13, _encode_kvs(str(hv["key"]), hv["value"])))
        else:
            out.extend(f_msg(13, _encode_kvs(str(hv[0]), hv[1])))

    if fight_dict.get("round") is not None:
        out.extend(f_int(14, int(fight_dict["round"])))
    if fight_dict.get("damage_record") is not None:
        out.extend(f_str(15, str(fight_dict["damage_record"])))

    for bp in fight_dict.get("bout_position") or []:
        bp_parts = [f_str(1, str(bp["key"]))]
        for info in bp.get("infos") or []:
            bp_parts.append(f_msg(2, _encode_kvs(str(info["key"]), info["value"])))
        out.extend(f_msg(16, b"".join(bp_parts)))

    if fight_dict.get("sex") is not None:
        out.extend(f_str(17, str(fight_dict["sex"])))
    if fight_dict.get("team_power") is not None:
        out.extend(f_str(18, str(fight_dict["team_power"])))

    return bytes(out)


# ---------- Request decoders ----------

def decode_req_team_list(data: bytes) -> dict[str, int]:
    """Decode Req_Team_List (10401)."""
    f = _fields_dict(data)
    return {
        "team": int(f[1][0]) if 1 in f else 1,
        "ext": int(f[2][0]) if 2 in f else 0,
    }


def decode_req_team_change(data: bytes) -> dict[str, Any]:
    """Decode Req_Team_Change (10402)."""
    f = _fields_dict(data)
    form_id = 1
    form_list: list[dict[str, str]] = []
    combat = 0
    jialiid = 0

    if 2 in f:
        ff = _fields_dict(f[2][0])
        if 1 in ff:
            form_id = int(ff[1][0])
        if 2 in ff:
            for raw_kv in ff[2]:
                kv = _fields_dict(raw_kv)
                k = kv[1][0].decode("utf-8", errors="replace") if 1 in kv else ""
                v = kv[2][0].decode("utf-8", errors="replace") if 2 in kv else ""
                form_list.append({"key": k, "value": v})
        if 3 in ff:
            combat = int(ff[3][0])
        if 4 in ff:
            jialiid = int(ff[4][0])

    return {
        "team": int(f[1][0]) if 1 in f else 1,
        "form_id": form_id,
        "form_list": form_list,
        "combat": combat,
        "jialiid": jialiid,
        "room_id": int(f[3][0]) if 3 in f else 0,
        "room_index": f[4][0].decode("utf-8", errors="replace") if 4 in f else "",
    }


def decode_req_strike_fight(data: bytes) -> dict[str, int]:
    """Decode Req_Strike_Fight (10504)."""
    f = _fields_dict(data)
    return {"type": int(f[1][0]) if 1 in f else 1}


def decode_req_fight_config(data: bytes) -> dict[str, Any]:
    """Decode Req_Fight_Config (11574)."""
    f = _fields_dict(data)
    return {
        "fight_id": f[1][0].decode("utf-8", errors="replace") if 1 in f else "",
        "type": int(f[2][0]) if 2 in f else 1,
    }
