"""Zero-dependency dynamic Protobuf schema parser & wire codec for 山海经.

Parses ``proto_7e2aef26.proto`` (all 2307 messages) and ``proto_86e0e50b.json``
(msgId <-> msgName) once as a thread-safe singleton using Python stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import struct
import threading
from typing import Any

PROTO_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"
PROTO_JSON_PATH = r"E:\com\山海经\client\resource\proto\proto_86e0e50b.json"

_SCALAR_TYPES = frozenset(("int32", "string"))
_MSG_HEADER_RE = re.compile(r"^\s*message\s+([A-Za-z0-9_]+)\s*\{\s*(.*)$")
_FIELD_RE = re.compile(
    r"^\s*(required|optional|repeated)\s+([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*=\s*(\d+)\s*;"
)

_INIT_LOCK = threading.RLock()
_INITIALIZED = False
_SCHEMAS: dict[str, list[dict[str, Any]]] = {}
_FIELDS_BY_NUM: dict[str, dict[int, dict[str, Any]]] = {}
_ID_TO_NAME: dict[int, str] = {}
_NAME_TO_ID: dict[str, int] = {}


def _strip_comment(line: str) -> str:
    idx = line.find("//")
    return line[:idx] if idx != -1 else line


def _ensure_loaded() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    with _INIT_LOCK:
        if _INITIALIZED:
            return
        if not os.path.exists(PROTO_PATH):
            raise FileNotFoundError(f"Proto file not found: {PROTO_PATH}")
        if not os.path.exists(PROTO_JSON_PATH):
            raise FileNotFoundError(f"Proto JSON mapping not found: {PROTO_JSON_PATH}")

        schemas: dict[str, list[dict[str, Any]]] = {}
        fields_by_num: dict[str, dict[int, dict[str, Any]]] = {}

        current_name: str | None = None
        current_fields: list[dict[str, Any]] = []

        with open(PROTO_PATH, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = _strip_comment(raw_line).strip()
                if not line:
                    continue
                if current_name is None:
                    m_hdr = _MSG_HEADER_RE.match(line)
                    if m_hdr:
                        current_name = m_hdr.group(1)
                        current_fields = []
                        rest = m_hdr.group(2).strip()
                        if rest:
                            # Handle single-line `message Foo { ... }` if ever encountered.
                            if rest.endswith("}"):
                                body_part = rest[:-1].strip()
                                for stmt in body_part.split(";"):
                                    s = stmt.strip()
                                    if s:
                                        m_f = _FIELD_RE.match(s + ";")
                                        if m_f:
                                            _append_field(current_fields, m_f)
                                schemas[current_name] = current_fields
                                fields_by_num[current_name] = {
                                    fld["number"]: fld for fld in current_fields
                                }
                                current_name = None
                                current_fields = []
                else:
                    if line == "}":
                        schemas[current_name] = current_fields
                        fields_by_num[current_name] = {
                            fld["number"]: fld for fld in current_fields
                        }
                        current_name = None
                        current_fields = []
                        continue
                    m_f = _FIELD_RE.match(line)
                    if m_f:
                        _append_field(current_fields, m_f)

        with open(PROTO_JSON_PATH, "r", encoding="utf-8") as f:
            raw_map = json.load(f)

        id_to_name: dict[int, str] = {}
        name_to_id: dict[str, int] = {}
        for k, v in raw_map.items():
            if str(k).lstrip("-").isdigit():
                mid = int(k)
                mname = str(v)
                id_to_name[mid] = mname
                name_to_id[mname] = mid

        _SUPPLEMENTAL_PROTO_SPECS: dict[int, tuple[str, list[dict[str, Any]]]] = {
            11508: (
                "Req_Feedback",
                [
                    {"label": "optional", "type": "int32", "name": "type", "number": 1, "is_scalar": True},
                    {"label": "optional", "type": "string", "name": "content", "number": 2, "is_scalar": True},
                ],
            ),
            11522: (
                "Req_BindYqsQQ",
                [
                    {"label": "optional", "type": "string", "name": "qq", "number": 1, "is_scalar": True},
                ],
            ),
            31522: (
                "Res_BindYqsQQ",
                [
                    {"label": "optional", "type": "int32", "name": "suc", "number": 1, "is_scalar": True},
                ],
            ),
            16607: (
                "Req_Mist_CatchInfo",
                [
                    {"label": "optional", "type": "int32", "name": "msg", "number": 1, "is_scalar": True},
                ],
            ),
            36607: (
                "Res_Mist_CatchInfo",
                [
                    {"label": "optional", "type": "int32", "name": "suc", "number": 1, "is_scalar": True},
                    {"label": "repeated", "type": "string", "name": "infos", "number": 2, "is_scalar": True},
                ],
            ),
        }
        for s_mid, (s_name, s_fields) in _SUPPLEMENTAL_PROTO_SPECS.items():
            if s_mid not in id_to_name:
                id_to_name[s_mid] = s_name
                name_to_id.setdefault(s_name, s_mid)
            if s_name not in schemas:
                schemas[s_name] = s_fields
                fields_by_num[s_name] = {fld["number"]: fld for fld in s_fields}

        _SCHEMAS.clear()
        _SCHEMAS.update(schemas)
        _FIELDS_BY_NUM.clear()
        _FIELDS_BY_NUM.update(fields_by_num)
        _ID_TO_NAME.clear()
        _ID_TO_NAME.update(id_to_name)
        _NAME_TO_ID.clear()
        _NAME_TO_ID.update(name_to_id)
        _INITIALIZED = True


def _append_field(target: list[dict[str, Any]], m_f: re.Match[str]) -> None:
    label, ftype, fname, num_str = m_f.groups()
    target.append(
        {
            "label": label,
            "type": ftype,
            "name": fname,
            "number": int(num_str),
            "is_scalar": ftype in _SCALAR_TYPES,
        }
    )


# ---------- Low-level wire primitives ----------

def _encode_varint(n: int) -> bytes:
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


def _to_signed_int(val: int) -> int:
    """Convert 64-bit two's complement unsigned varint back to signed Python int."""
    if val >= (1 << 63):
        return val - (1 << 64)
    return val


def _coerce_int(val: Any) -> int:
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(val)
    s = str(val).strip()
    if not s:
        return 0
    try:
        return int(s)
    except ValueError:
        return int(float(s))


def _encode_scalar(field_num: int, ftype: str, val: Any) -> bytes:
    if ftype == "int32":
        return _encode_varint((field_num << 3) | 0) + _encode_varint(_coerce_int(val))
    raw = str(val).encode("utf-8")
    return _encode_varint((field_num << 3) | 2) + _encode_varint(len(raw)) + raw


def _encode_len_delim(field_num: int, body: bytes) -> bytes:
    return _encode_varint((field_num << 3) | 2) + _encode_varint(len(body)) + body


def _coerce_tuple_to_dict(msg_type: str, seq: tuple[Any, ...] | list[Any]) -> dict[str, Any]:
    """Map positional tuple/list (e.g. (k, v) for Key_Value / Key_Value_String) to field dict."""
    schema = _SCHEMAS.get(msg_type)
    if not schema:
        return {}
    out: dict[str, Any] = {}
    for idx, fld in enumerate(schema):
        if idx < len(seq):
            out[fld["name"]] = seq[idx]
    return out


# ---------- Public schema query APIs ----------

def get_message_schema(msg_name: str) -> list[dict[str, Any]] | None:
    """Return ordered list of field descriptors for ``msg_name``, or None if unknown."""
    _ensure_loaded()
    schema = _SCHEMAS.get(str(msg_name))
    if schema is None:
        return None
    return [dict(fld) for fld in schema]


def get_msg_name(msg_id: int) -> str | None:
    """Return protocol message name for numeric ``msg_id``, or None if unknown."""
    _ensure_loaded()
    return _ID_TO_NAME.get(int(msg_id))


def get_msg_id(msg_name: str) -> int | None:
    """Return numeric msg_id for ``msg_name``, or None if unknown."""
    _ensure_loaded()
    return _NAME_TO_ID.get(str(msg_name))


def get_response_msg_id(req_msg_id: int) -> int | None:
    """Resolve response msg_id for ``req_msg_id`` via matching Res_ name or 1xxxx/2xxxx->3xxxx/4xxxx."""
    _ensure_loaded()
    req_id = int(req_msg_id)
    req_name = _ID_TO_NAME.get(req_id)
    if req_name and req_name.startswith("Req_"):
        stem = req_name[4:]
        for res_name in ("Res_" + stem, "Res_" + stem + "_Back"):
            if res_name in _NAME_TO_ID:
                return _NAME_TO_ID[res_name]

    if 10000 <= req_id < 30000:
        cand = req_id + 20000
        if cand in _ID_TO_NAME:
            return cand
    return None


def build_default_response(req_msg_id: int) -> tuple[int, bytes] | None:
    """Build a valid schema-default response (res_id, body) for an unhandled request msg_id."""
    res_id = get_response_msg_id(req_msg_id)
    if res_id is None:
        return None
    res_name = _ID_TO_NAME.get(res_id)
    if not res_name or not res_name.startswith("Res_") or res_name not in _SCHEMAS:
        return None
    return res_id, encode_by_id(res_id, {})


def list_all_messages() -> list[str]:
    """Return all parsed message names from proto_7e2aef26.proto."""
    _ensure_loaded()
    return list(_SCHEMAS.keys())


# ---------- Public encode / decode APIs ----------

def encode_msg(msg_name: str, data: dict[str, Any] | None = None) -> bytes:
    """Encode a Python dict into protobuf wire bytes according to ``msg_name`` schema."""
    _ensure_loaded()
    schema = _SCHEMAS.get(msg_name)
    if schema is None:
        raise KeyError(f"Unknown protobuf message: {msg_name}")
    src = data if isinstance(data, dict) else {}
    out = bytearray()

    for fld in schema:
        label = fld["label"]
        ftype = fld["type"]
        fname = fld["name"]
        fnum = fld["number"]
        is_scalar = fld["is_scalar"]

        if label == "repeated":
            items = src.get(fname)
            if items is None:
                continue
            if isinstance(items, dict) and not is_scalar:
                entries: Any = list(items.items())
            elif isinstance(items, (list, tuple)):
                entries = items
            else:
                entries = [items]

            for elem in entries:
                if elem is None:
                    continue
                if is_scalar:
                    out.extend(_encode_scalar(fnum, ftype, elem))
                elif isinstance(elem, dict):
                    out.extend(_encode_len_delim(fnum, encode_msg(ftype, elem)))
                elif isinstance(elem, (tuple, list)):
                    mapped = _coerce_tuple_to_dict(ftype, elem)
                    out.extend(_encode_len_delim(fnum, encode_msg(ftype, mapped)))
                else:
                    raise TypeError(
                        f"Unsupported element type {type(elem).__name__} for repeated {msg_name}.{fname}"
                    )
            continue

        val = src.get(fname)
        if val is None:
            if label == "optional":
                continue
            # Auto-fill zero value for missing required fields.
            if ftype == "int32":
                out.extend(_encode_scalar(fnum, ftype, 0))
            elif ftype == "string":
                out.extend(_encode_scalar(fnum, ftype, ""))
            else:
                out.extend(_encode_len_delim(fnum, encode_msg(ftype, {})))
            continue

        if is_scalar:
            out.extend(_encode_scalar(fnum, ftype, val))
        else:
            if isinstance(val, (tuple, list)):
                val = _coerce_tuple_to_dict(ftype, val)
            elif not isinstance(val, dict):
                val = {}
            out.extend(_encode_len_delim(fnum, encode_msg(ftype, val)))

    return bytes(out)


def decode_msg(msg_name: str, raw: bytes) -> dict[str, Any]:
    """Decode protobuf wire bytes into a Python dict according to ``msg_name`` schema."""
    _ensure_loaded()
    schema = _SCHEMAS.get(msg_name)
    if schema is None:
        raise KeyError(f"Unknown protobuf message: {msg_name}")
    by_num = _FIELDS_BY_NUM[msg_name]

    out: dict[str, Any] = {}
    for fld in schema:
        if fld["label"] == "repeated":
            out[fld["name"]] = []

    buf = bytes(raw or b"")
    pos = 0
    length = len(buf)

    while pos < length:
        tag, pos = _read_varint(buf, pos)
        fnum = tag >> 3
        wtype = tag & 0x07

        if wtype == 0:
            raw_val, pos = _read_varint(buf, pos)
            wire_val: Any = raw_val
        elif wtype == 1:
            if pos + 8 > length:
                raise ValueError(f"Unexpected EOF reading 64-bit field {fnum} in {msg_name}")
            wire_val = struct.unpack_from("<Q", buf, pos)[0]
            pos += 8
        elif wtype == 2:
            size, pos = _read_varint(buf, pos)
            if pos + size > length:
                raise ValueError(f"Unexpected EOF reading length-delimited field {fnum} in {msg_name}")
            wire_val = buf[pos : pos + size]
            pos += size
        elif wtype == 5:
            if pos + 4 > length:
                raise ValueError(f"Unexpected EOF reading 32-bit field {fnum} in {msg_name}")
            wire_val = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
        else:
            raise ValueError(f"Unsupported wire type {wtype} at field {fnum} in {msg_name}")

        fld = by_num.get(fnum)
        if fld is None:
            continue

        label = fld["label"]
        ftype = fld["type"]
        fname = fld["name"]

        if label == "repeated":
            if ftype == "int32":
                if wtype == 2:
                    p_pos = 0
                    p_len = len(wire_val)
                    while p_pos < p_len:
                        pv, p_pos = _read_varint(wire_val, p_pos)
                        out[fname].append(_to_signed_int(pv))
                else:
                    out[fname].append(_to_signed_int(wire_val))
            elif ftype == "string":
                out[fname].append(
                    wire_val.decode("utf-8", errors="replace")
                    if isinstance(wire_val, (bytes, bytearray))
                    else str(wire_val)
                )
            else:
                out[fname].append(decode_msg(ftype, wire_val))
        else:
            if ftype == "int32":
                out[fname] = _to_signed_int(wire_val)
            elif ftype == "string":
                out[fname] = (
                    wire_val.decode("utf-8", errors="replace")
                    if isinstance(wire_val, (bytes, bytearray))
                    else str(wire_val)
                )
            else:
                out[fname] = decode_msg(ftype, wire_val)

    # Ensure required fields always exist in decoded dict even if omitted on wire.
    for fld in schema:
        if fld["label"] == "required" and fld["name"] not in out:
            ftype = fld["type"]
            if ftype == "int32":
                out[fld["name"]] = 0
            elif ftype == "string":
                out[fld["name"]] = ""
            else:
                out[fld["name"]] = decode_msg(ftype, b"")

    return out


def encode_by_id(msg_id: int, data: dict[str, Any] | None = None) -> bytes:
    """Encode message payload by numeric protocol ``msg_id``."""
    name = get_msg_name(int(msg_id))
    if name is None:
        raise KeyError(f"Unknown protobuf msg_id: {msg_id}")
    return encode_msg(name, data)


def decode_by_id(msg_id: int, raw: bytes) -> dict[str, Any]:
    """Decode message payload by numeric protocol ``msg_id``."""
    name = get_msg_name(int(msg_id))
    if name is None:
        raise KeyError(f"Unknown protobuf msg_id: {msg_id}")
    return decode_msg(name, raw)
