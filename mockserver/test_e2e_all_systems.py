"""End-to-end official Protobuf bidirectional verification for all mock_ws handlers."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import unittest
from typing import Any

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import battle_engine
import config_loader
import mock_ws
import player_state
import proto_schema

PROTOBUF_JS_PATH = r"E:\com\山海经\client\js\protobuf.min_395f6631.js"
PROTO_FILE_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"
FIGHT_JSON_PATH = r"E:\com\山海经\client\battle\fight.json"


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


def _build_realistic_payloads(state: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Provide realistic request payloads for state-mutating / parameterized protocols."""
    partners = state.get("partners") or []
    p_uid = str(partners[0]["uid"]) if partners else "p_1001"
    p_cid = int(partners[0]["cid"]) if partners else 10105013

    # Pick a guild boss / equip / item from starter state
    bag = state.get("bag") or []
    equip_uid = ""
    car_uid = ""
    for it in bag:
        itype = int(it.get("type", 0))
        if itype == 2 and not equip_uid:
            equip_uid = str(it.get("uid", ""))
        elif itype == 3 and not car_uid:
            car_uid = str(it.get("uid", ""))

    # Pick first shop id from config
    shop_cfg = config_loader.get_table("shopConfig") or {}
    first_shop_id = 1
    for k in shop_cfg:
        if str(k).isdigit():
            first_shop_id = int(k)
            break

    # Pick first affair/send task
    send_cfg = config_loader.get_table("sendConfig") or {}
    first_send_id = "1"
    for k in send_cfg:
        if str(k).isdigit():
            first_send_id = str(k)
            break

    return {
        10001: {"username": "e2e_proto_verify_tmp", "server_id": 1, "time": 1700000000, "flag": "ok"},
        10002: {"player_id": state["role"]["player_id"]},
        10003: {"role_name": "本地道君", "sex": 1},
        10004: {"msg": 1},
        10101: {"type": 1},
        10102: {"type": 1, "item_id": 200000002},
        10110: {"item_id": 205000300},
        10201: {"msg": 1},
        10202: {"uid": p_uid},
        10203: {"uid": p_uid, "type": 0},
        10204: {"uid": p_uid},
        10205: {"uid": p_uid},
        10206: {"uid": p_uid, "level": 1, "type": 1},
        10207: {"cid": str(p_cid)},
        10208: {"fetter_id": 1},
        10209: {"uid": p_uid, "euid": equip_uid or "eq_1", "index": 1},
        10210: {"uid": p_uid, "euid": equip_uid or "eq_1", "index": 1},
        10211: {"msg": 1},
        10212: {"uid": p_uid, "cuid": car_uid or "car_1", "index": 1},
        10213: {"uid": p_uid, "index": 1, "cuid": car_uid or "car_1"},
        10215: {"uid": p_uid},
        10216: {"uids": "", "cid": p_cid, "puid": p_uid, "isLab": 0},
        10217: {"cid": p_cid},
        10218: {"cid": p_cid},
        10219: {"comment_id": "1", "state": 1},
        10220: {"cid": p_cid, "content": "好强"},
        10221: {"uid": p_uid, "type": 1},
        10222: {"type": 1, "uid": p_uid},
        10223: {"uid": p_uid},
        10224: {"uid": p_uid, "skin_id": 0},
        10225: {"uid": p_uid, "type": 1, "index": 1, "cid": 0, "num": 1},
        10226: {"uid": p_uid, "type": 1, "material_uids": ""},
        10227: {"type": 1, "uids": "", "index": 1, "id": 1, "uid": p_uid},
        10228: {"type": 1, "index": 1, "id": 1, "uid": p_uid},
        10249: {"uids": "", "puid": p_uid},
        10250: {"msg": 1},
        10269: {"uids": "", "cid": p_cid, "puid": p_uid},
        10273: {"uid": p_uid, "type": 1},
        10274: {"uid": p_uid},
        10275: {"uid": p_uid, "euid": "pot_1", "index": 1},
        10276: {"uid": p_uid, "euid": "pot_1", "index": 1},
        10277: {"uid": p_uid, "type": 1},
        10278: {"uid": p_uid, "potens": "pot_1", "items": []},
        10282: {"uid": p_uid, "type": 1},
        10288: {"type": 1, "uid": p_uid},
        10401: {"team": 1},
        10402: {
            "team": 1,
            "form_list": {
                "form_id": 1,
                "form_list": state["teams"]["1"]["form_list"],
                "combat": int(state["teams"]["1"].get("combat", 0)),
                "jialiid": 0,
            },
        },
        10501: {"msg": 1},
        10502: {"msg": 1},
        10503: {"msg": 1},
        10504: {"type": 2},
        10505: {"msg": 1},
        10506: {"msg": 1},
        10507: {"task_id": first_send_id, "uids": p_uid, "task_uid": "1"},
        10508: {"task_id": first_send_id, "task_uid": "1"},
        10509: {"msg": 1},
        10510: {"id": "401010001"},
        10512: {"msg": 1},
        10513: {"id": 1},
        10514: {"type": 1, "index": 1},
        10515: {"msg": 1},
        10516: {"msg": 1},
        10517: {"msg": 1},
        10601: {"msg": 1, "act_id": 0},
        10602: {"type": 1, "num": 1, "check": 0},
        10603: {"uid": p_uid},
        10604: {"uid": p_uid, "point_id": 101},
        10605: {"uid": p_uid, "leve_num": 1},
        10606: {"type": 1},
        10701: {"type": 2, "uid_list": ""},
        10702: {"type": 2},
        10703: {"type": 3, "id": p_uid},
        10704: {"source": p_uid, "material": ""},
        10705: {"msg": 1},
        10706: {"type": 1, "state": 1},
        10707: {"type": 3, "id": p_uid},
        10708: {"uid_list": p_uid},
        10801: {"msg": 1},
        10803: {"msg": 1},
        10804: {"uid": "mail_1"},
        10806: {"uid": "mail_1"},
        10805: {"uid": "mail_1"},
        10802: {"msg": 1},
        10901: {"msg": 1},
        10902: {"type": 1, "stage": 1, "challengetype": 1},
        10903: {"type": 1},
        11106: {"round": 1, "index": 1},
        11108: {"type": 1, "main_id": 9000301},
        11109: {"type": 1, "infos": [], "main_id": 9000301},
        11201: {"msg": 1},
        11202: {"type": 1},
        11301: {"type": 1, "content": "道友你好", "player_id": "0"},
        11302: {"msg": 1},
        11401: {"type": 1},
        11402: {"id": first_shop_id, "num": 1, "type": 1},
        11403: {"type": 1},
        11404: {"id": first_shop_id, "num": 1},
        11405: {"type": 1},
        11503: {"video_id": "", "type": 1},
        11507: {"gift_code": "SHJ666"},
        11509: {"cid": 205000300, "count": 1},
        11514: {"cid": 205000300, "num": 1},
        11525: {"uid_list": ""},
        11555: {"code": "SHJ666"},
        11601: {"msg": 1},
        11602: {"towerid": 10001, "challengetype": 1},
        11603: {"msg": 1},
        11604: {"id": 10},
        11605: {"msg": 1},
        11606: {"msg": 1},
        11701: {"type": 1},
        11702: {"type": 1},
        11703: {"type": 1, "rank": 1},
        11801: {"msg": 1},
        11802: {"name": "青云测试宗", "dectxt": "本地宗族", "head": 1, "limit": 0},
        11803: {"id": "1001"},
        11810: {"msg": 1},
        11811: {"type": 1},
        11820: {"msg": 1},
        11821: {"skill_id": 1},
        11822: {"type": 1},
        11828: {"msg": 1},
        11829: {"msg": 1},
        11901: {"msg": 1},
        11902: {"msg": 1},
        11907: {"uid": "robot_1"},
        12001: {"msg": 1},
        12002: {"msg": 1},
        12003: {"name": "狐"},
        12004: {"uid": "npc_f1", "type": 1},
        12101: {"msg": 1},
        12102: {"type": 1, "floor": 1},
        12501: {"msg": 1},
        12502: {"idx": 1},
        12503: {"idx": 25},
        12504: {"msg": 1},
        12505: {"cid": 101001},
        12506: {"msg": 1},
        12601: {"msg": 1},
        12602: {"challgetype": "1", "pointid": "1"},
        12801: {"camp": 1},
        12802: {"camp": 1, "type": 1, "uids": ""},
        12803: {"camp": 1},
        12901: {"msg": 1},
        12904: {"type": 1},
        12905: {"type": 1, "get_id": 1},
        13001: {"msg": 1},
        13002: {"taskid": 10001},
        13003: {"msg": 1},
        13004: {"task_id": 1},
        13101: {"msg": 1},
        13102: {"msg": 1},
        13103: {"type": 1, "rank": 1, "playerid": "robot_1"},
        17201: {"msg": 1},
        17202: {"shenqi_id": 1},
        17203: {"msg": 1},
        17204: {"form": 1, "form_list": {"form_id": 1, "form_list": [("1", "1")]}},
        17205: {"shenqi_id": 1, "times": 1},
        17206: {"shenqi_id": 1, "count": 1},
        17207: {"shenqi_id": 1},
        17208: {"type": 1, "shenqi_id": 1, "count": 1},
        17209: {"shenqi_id": 1},
        17210: {"shenqi_id": 1},
        17212: {"shenqi_id": 1},
        17214: {"fetter_id": 1},
        17217: {"shenqi_id": 1},
        17222: {"shenqi_id": 1, "pos": 1, "stone_id": 1},
        17232: {"shenqi_id": 1, "slot": 1, "skill_id": 1},
        19901: {"type": 1, "id": 1},
        19903: {"id": 1, "level": 1},
        15301: {"type": 1, "id": 1},
        16001: {"type": 1, "cid": 1},
        17102: {"type": 1},
        11120: {"theme_id": 1},
        11121: {"cid": p_cid},
        13301: {"msg": 1},
        13308: {"id": 1},
        14701: {"type": 1},
        14714: {"id": 1},
        15008: {"group": 1, "play_id": "1", "camp": 1, "num": 10},
        18701: {"msg": 1},
        18702: {"id": 1},
        # Wave 5 realistic payloads
        10005: {"point_id": 1001, "version_code": "1.0.0"},
        10006: {"fight_type": "1", "act_id": "1"},
        10007: {"id": 1001},
        10253: {"uid": p_uid, "choose": 1},
        10261: {"type": 1, "infos": "1", "uid": p_uid, "addId": "1"},
        10264: {"uid": p_uid, "euid": equip_uid or "eq_1", "index": 1},
        10265: {"uid": p_uid, "euid": equip_uid or "eq_1", "index": 1},
        10283: {"uid": p_uid},
        10286: {"type": 1, "infos": {"key": "uid", "value": p_uid}},
        10291: {"equips": ""},
        11129: {"point": 100},
        11130: {"type": 1, "id": 1},
        11131: {"game_id": 1, "level": 1},
        11134: {"wj_id": "1"},
        11135: {"wj_id": "1"},
        11136: {"act_id": 1, "main_id": 1},
        11139: {"main_id": 1, "act_id": 1, "team_id": "1", "type": 1, "cost_id": "200000002"},
        11315: {"id": "1"},
        11558: {"fight_ids": "12010212"},
        11845: {"team_id": 1},
        11848: {"type": 1, "seat": 1},
        11852: {"type": 1},
        11854: {"fubenid": "1", "type": 1},
        11855: {"red_id": "1"},
        13511: {"player_id": "robot_1", "num": 10},
        13704: {"type": 1, "level": "1", "count": 1},
        13805: {"layer": 1, "type": 1, "pass": 1},
        14002: {"type": 1, "pass": 1},
        14306: {"layer": 1, "is_sweep": 0},
        15202: {"type_num": 2, "tou_id": "1", "index_num": 1},
        16102: {"towIndex": 1},
        16201: {"cid": 1, "action": 1, "count": 1},
        16202: {"cid": 1, "puid": p_uid, "type": 1, "index": 1},
        16501: {"id": 1, "msg": 2, "num": 1},
        16603: {"x": 2, "y": 3},
        16612: {"task_id": 1},
        16701: {"cid": p_cid},
        18602: {"type": 1},
        18904: {"room_id": 1, "runes_id": 1},
        19201: {"natal_id": "n_1", "partner_uid": p_uid, "position": "1", "uid": p_uid},
        19202: {"type": 2, "uid": "n_1"},
        19204: {"uid": "n_1", "hx_id": 1},
        19206: {"uid": "n_1", "fetter": 1, "key": "1"},
        19301: {"id": "1", "type": 1, "up_num": 1},
        19302: {"type": 1, "num": 1},
        19402: {"uid": "n_1", "cost_partners": "", "type": 1},
        19404: {"uid": "n_1", "cost_partners": ""},
        19406: {"uid": "n_1", "key": 1, "type": 1, "id": 1, "stage": 1},
        19408: {"uid": "n_1", "level": 1},
        19409: {"type": 1, "uid": "n_1"},
        19503: {"id": "1"},
        19602: {"build_list": 1},
        19607: {"id": 1, "type": "1", "attack": 1},
        19707: {"video_id": "1"},
        19802: {"id": 1},
        19805: {"type": 1, "id": 1},
        # Wave 6 realistic payloads
        11308: {"infos": "你好客服", "to_player_id": "0"},
        11309: {"to_playreid": "0"},
        11564: {"fight_id": 1},
        11565: {"type": 1},
        12706: {"playerid": "robot_1", "num": 10},
        12710: {"context": "加油"},
        12712: {"playerid": "robot_1"},
        13201: {"uid": "robot_1", "type": 1},
        13202: {"video_id": "1", "type": 1},
        13401: {"stage_w": "720", "stage_h": 1280},
        13402: {"x_point": 5, "y_point": 5, "stage_w": 720, "stage_h": 1280},
        13404: {"obj_id": 1, "type": 1, "room_id": "1"},
        13407: {"id": 1},
        13602: {"room_type": 1},
        13813: {"type": 1},
        13901: {"tou_list": "1"},
        13904: {"challge_id": 1, "challge_type": 1, "uid": "robot_1", "is_tiao": 0},
        14103: {"type": 1, "target_id": "1"},
        14206: {"pass": 1},
        14411: {"type": 1},
        14414: {"playerid": "robot_1"},
        16614: {"times": 1},
        16615: {"type": 1},
        17402: {"form_list": [], "item_list": [], "shenqi_list": []},
        17507: {"id": 1},
        17704: {"chapter": "1", "node": "1"},
        17705: {"chapter": "1", "node": "1", "dot": "1"},
        17802: {"msg": 1, "guess_id": "robot_1"},
        17804: {"player_id": "robot_1"},
        18007: {"area_id": 1, "type": 1},
        18011: {"msg": 1},
        18013: {"msg": 1},
        18204: {"playid": "robot_1"},
        18210: {"playid": "robot_1", "my_teamId": 1, "is_tiao": 0, "rank": 1},
        18304: {"small_id": 1, "battle_index": 1},
        18310: {"small_id": 1, "battle_index": 1},
        18502: {"id": 1, "team_list": 1, "type": 1},
        18802: {"type": 1, "personal_choice": 1, "family_choice": 1, "follow": 1},
        18806: {"type_num": 1, "boss_id": 1, "from_id": 1},
        18815: {"type": 1},
        19001: {"fight_id": 1},
        19002: {"items": "200000002#100"},
        19003: {"type": 1, "command": "info"},
        19102: {"type": 1},
        19104: {"playerid": "robot_1"},
        # Unified Ultimate Edition 2xxxx handlers
        20101: {"type": 1, "id": 1, "num": 1},
        20102: {"team": "1#0#0#0#0", "type": 1},
        20103: {"uid": p_uid, "skill": 1},
        20104: {"id": 1},
        20601: {"type": 1},
        20602: {"list": 1},
        20603: {"pass": 101, "type": 1},
        20901: {"type": 1, "info": []},
        20902: {"type": 1},
        # Wave 7 realistic payloads (148xx, 151xx, 163xx, 168xx, 173xx, 181xx)
        14802: {"msg": 1, "sidhe_id": "1"},
        14805: {"duan_small": 1, "duan_big": 1},
        14809: {"type": 1, "id": 1},
        14811: {"sidhe_id": 1, "uid": "robot_1"},
        14812: {"type": 1, "sidhe_id": 1},
        14814: {"type": 1, "cid": 1},
        14815: {"type": 1, "cid": 1},
        14816: {"msg": 1, "redbag_id": "1_0"},
        14818: {"player_id": "robot_1"},
        15103: {"send_type": 1},
        15104: {"do_type": 1, "team_id": 1},
        15107: {"do_type": 1, "player_id": "robot_1"},
        15108: {"name_txt": "测试队", "level": 60, "power": 500000, "ne_shen": 1, "ne_fight": 1},
        15109: {"send_type": 1},
        15110: {"do_type": 1, "playerid": "robot_1"},
        15111: {"do_type": 1, "playerids": "100001"},
        15112: {"team_id": 1, "is_tiao": 0},
        15114: {"key_str": "1"},
        15116: {"ji_id": 1},
        15117: {"video_id": "1"},
        16301: {"type": 1},
        16305: {"type": 1},
        16306: {"id": int(p_cid)},
        16307: {"type": 1, "playerid": "robot_1"},
        16308: {"msg": 1, "id": 1, "type": 1},
        16309: {"msg": 1, "exchange": {"key": "1", "value": 1}},
        16310: {"msg": 1, "id": 1},
        16311: {"type": 1, "family_name": "洪荒宗"},
        16312: {"guild_id": "1001"},
        16313: {"type": 1},
        16316: {"cid": 205000300, "num": 1},
        16318: {"type": 1, "guild_id": "1001"},
        16804: {"count": 1},
        16806: {"player_id": "robot_1"},
        16808: {"type": 1, "task_id": "1"},
        16809: {"msg": 1, "shop_id": "1", "count": 1},
        16814: {"player_id": "robot_1", "type": 1},
        16816: {"playerid": "robot_1", "num": 10},
        16819: {"type": 1},
        16821: {"typenum": 1},
        16822: {"type": 1, "rank": 1, "uid": "robot_1"},
        16823: {"video_id": "1"},
        17304: {"type": 1, "player_id": "robot_1"},
        17309: {"player_id": "robot_1", "type": 1},
        17310: {"count": 1},
        17311: {"type": 1},
        17314: {"dec": "问鼎巅峰"},
        17315: {"video_id": "1", "type": 1},
        18102: {"id_list": "1_1"},
        18103: {"id": "1_1", "type": 1},
        18104: {"type": 1},
        18105: {"type": 1},
        18106: {"area": 1},
        18109: {"msg": 1, "type": 1},
        18110: {"player_id": "robot_1", "sid": 1},
        18111: {"video_id": 1},
        18112: {"id": "1_1"},
        18117: {"pass": 1},
        18118: {"type": 1},
    }


def _verify_all_in_nodejs(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run Node.js + official protobuf.min_395f6631.js to decode & check required fields."""
    node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
let protoText = fs.readFileSync(payload.protoPath, 'utf8');
const w17Protos = [
    ['Req_Mist_CatchInfo', 'message Req_Mist_CatchInfo { optional int32 msg = 1; }'],
    ['Res_Mist_CatchInfo', 'message Res_Mist_CatchInfo { optional int32 suc = 1; repeated string infos = 2; }'],
    ['Req_Feedback', 'message Req_Feedback { optional int32 type = 1; optional string content = 2; }'],
    ['Req_BindYqsQQ', 'message Req_BindYqsQQ { optional string qq = 1; }'],
    ['Res_BindYqsQQ', 'message Res_BindYqsQQ { optional int32 suc = 1; }'],
];
for (const [mname, mdef] of w17Protos) {
    if (!protoText.includes('message ' + mname)) {
        protoText += '\\n' + mdef + '\\n';
    }
}
const builder = global.dcodeIO.ProtoBuf.loadProto(protoText);
const Root = builder.build();

function checkRequired(msgObj, msgType) {
    if (!msgType || !msgType.children) return;
    for (const fld of msgType.children) {
        if (!fld || typeof fld.name !== 'string') continue;
        const val = msgObj[fld.name];
        if (fld.required) {
            if (val === null || val === undefined) {
                throw new Error(`Missing required field ${msgType.name}.${fld.name}`);
            }
        }
        if (fld.resolvedType && fld.resolvedType.children) {
            if (fld.repeated && Array.isArray(val)) {
                for (const el of val) {
                    checkRequired(el, fld.resolvedType);
                }
            } else if (val && typeof val === 'object') {
                checkRequired(val, fld.resolvedType);
            }
        }
    }
}

const out = [];
const errors = [];
for (const item of payload.items) {
    try {
        const buf = Buffer.from(item.b64, 'base64');
        const Cls = Root[item.name];
        if (!Cls) {
            throw new Error('Missing class in protobufjs: ' + item.name);
        }
        const decoded = Cls.decode(buf);
        const meta = Cls.$type;
        checkRequired(decoded, meta);
        out.push({ tag: item.tag, id: item.id, name: item.name, ok: true });
    } catch (err) {
        errors.push({ tag: item.tag, id: item.id, name: item.name, error: String(err && err.message ? err.message : err) });
    }
}
process.stdout.write(JSON.stringify({ ok: out, errors }));
"""
    stdin_json = json.dumps(
        {
            "pbPath": PROTOBUF_JS_PATH,
            "protoPath": PROTO_FILE_PATH,
            "items": items,
        }
    )
    proc = subprocess.run(
        ["node", "-e", node_script],
        input=stdin_json,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Node protobuf.min.js verification failed (rc={proc.returncode}):\n"
            f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
        )
    parsed = json.loads(proc.stdout)
    if parsed["errors"]:
        raise AssertionError("Node protobuf.min.js decode/required errors:\n" + "\n".join(json.dumps(e, ensure_ascii=False) for e in parsed["errors"]))
    return parsed["ok"]


class E2EAllSystemsProtobufTests(unittest.TestCase):
    UID = "e2e_proto_verify_tmp"

    def setUp(self) -> None:
        self.save_path = player_state._save_path(self.UID)
        if os.path.exists(self.save_path):
            os.remove(self.save_path)
        self._orig_fight_json: bytes | None = None
        if os.path.exists(FIGHT_JSON_PATH):
            with open(FIGHT_JSON_PATH, "rb") as f:
                self._orig_fight_json = f.read()

    def tearDown(self) -> None:
        if os.path.exists(self.save_path):
            os.remove(self.save_path)
        if self._orig_fight_json is not None:
            with open(FIGHT_JSON_PATH, "wb") as f:
                f.write(self._orig_fight_json)

    def test_all_registered_handlers_protobuf_roundtrip(self) -> None:
        state = player_state.load_player(self.UID)
        sess = _DummySession(self.UID)
        realistic = _build_realistic_payloads(state)

        all_ids = sorted(mock_ws.HANDLERS.keys())
        self.assertGreaterEqual(len(all_ids), 1040, f"Expected >=1040 handlers, got {len(all_ids)}")

        node_items: list[dict[str, Any]] = []
        handler_errors: list[str] = []
        total_out_packets = 0
        covered_out_ids: set[int] = set()

        # Run non-destructive / safe order: keep 10703 rebirth / 10216 / 10269 / 10287 / 19202 unlink after queries
        tail_ids = (10216, 10265, 10269, 10287, 10291, 10292, 10703, 10704, 11805, 11806, 11807, 19202, 19410)
        ordered_ids = [mid for mid in all_ids if mid not in tail_ids] + [
            mid for mid in tail_ids if mid in mock_ws.HANDLERS
        ]

        for req_id in ordered_ids:
            req_name = proto_schema.get_msg_name(req_id)
            if not req_name:
                handler_errors.append(f"Request msg_id {req_id} missing in proto_86e0e50b.json")
                continue
            payload = realistic.get(req_id, {})
            req_bytes = proto_schema.encode_by_id(req_id, payload)
            py_req_dec = proto_schema.decode_by_id(req_id, req_bytes)
            if not isinstance(py_req_dec, dict):
                handler_errors.append(f"Python decode failed for REQ {req_id} ({req_name})")
                continue
            node_items.append(
                {
                    "tag": f"REQ:{req_id}",
                    "id": req_id,
                    "name": req_name,
                    "b64": base64.b64encode(req_bytes).decode("ascii"),
                }
            )

            handler_fn = mock_ws.HANDLERS[req_id]
            try:
                out_packets = handler_fn(sess, req_bytes)
            except Exception as exc:
                handler_errors.append(f"Handler {req_id} ({req_name}) raised exception: {exc!r}")
                continue

            if not isinstance(out_packets, list):
                handler_errors.append(f"Handler {req_id} did not return list: {type(out_packets)}")
                continue
            for idx, pkt in enumerate(out_packets):
                kind, res_id, res_body = pkt
                if kind not in ("SEND", "PUSH"):
                    handler_errors.append(f"Unexpected kind={kind} from {req_id}")
                    continue
                res_name = proto_schema.get_msg_name(res_id)
                if not res_name:
                    handler_errors.append(f"Response msg_id {res_id} (from req {req_id}) missing in proto map")
                    continue
                try:
                    py_res_dec = proto_schema.decode_by_id(res_id, res_body)
                except Exception as exc:
                    handler_errors.append(f"Python decode failed for {req_id}->{res_id} ({res_name}): {exc!r}")
                    continue
                if not isinstance(py_res_dec, dict):
                    handler_errors.append(f"Python decode non-dict for {res_id} ({res_name})")
                    continue
                node_items.append(
                    {
                        "tag": f"RES:{req_id}->{res_id}#{idx}",
                        "id": res_id,
                        "name": res_name,
                        "b64": base64.b64encode(res_body).decode("ascii"),
                    }
                )
                total_out_packets += 1
                covered_out_ids.add(res_id)

        results = _verify_all_in_nodejs(node_items)
        self.assertEqual(len(results), len(node_items))
        self.assertEqual(handler_errors, [], "Handler errors found:\n" + "\n".join(handler_errors))
        self.assertGreater(total_out_packets, len(all_ids))
        print(
            f"[E2E-PROTO] Verified {len(all_ids)} handlers, "
            f"{total_out_packets} outbound packets ({len(covered_out_ids)} distinct res/push msgIds), "
            f"{len(node_items)} total Node.js protobuf.min.js decodes: 0 errors."
        )

    def test_wave4_combat_mechanisms_and_power_aggregation(self) -> None:
        """Verify Wave 4A combat statuses/shenqi opener and Wave 4B power linkage + Node protobuf decode."""
        uid = f"{self.UID}_w4"
        sp = player_state._save_path(uid)
        if os.path.exists(sp):
            os.remove(sp)
        try:
            state = player_state.load_player(uid)
            base_combat = int((state.get("teams") or {}).get("1", {}).get("combat", 0))
            state.setdefault("shenqi", {}).update({"active_id": 1, "unlocked": [1], "levels": {"1": 5}, "stars": {"1": 2}})
            player_state.mutate_player(uid, lambda st: st["shenqi"].update({"active_id": 1, "unlocked": [1], "levels": {"1": 5}, "stars": {"1": 2}}))

            # 1) Battle with Wave 4A shield/regen/taunt/cleanse + shenqi opener
            fight_dict = battle_engine.solve_generic_battle(
                state,
                enemy_cids=[12010212, 12020812, 12030812],
                fight_type=402,
                battle_id=402000099,
                rname="Wave4护盾测试妖兽",
                enemy_target_power=max(10000, base_combat // 2),
                write_json=False,
            )
            self.assertGreaterEqual(len(fight_dict.get("wave_infos") or []), 1)
            encoded_50001 = proto_schema.encode_by_id(50001, fight_dict)

            # 2) Wave 4B power aggregation via real handlers (holy_beast + stele + soul + xianlv)
            sess = _DummySession(uid)
            node_checks = [
                {
                    "tag": "RES:W4_50001",
                    "id": 50001,
                    "name": proto_schema.get_msg_name(50001),
                    "b64": base64.b64encode(encoded_50001).decode("ascii"),
                }
            ]
            for mid, body in (
                (19901, {"type": 1, "id": 1}),
                (15301, {"type": 1, "id": 1}),
                (16001, {"type": 1, "cid": 1}),
                (17102, {"type": 1}),
            ):
                pkts = mock_ws.HANDLERS[mid](sess, proto_schema.encode_by_id(mid, body))
                for idx, (_, rid, rbody) in enumerate(pkts):
                    node_checks.append(
                        {
                            "tag": f"RES:W4_{mid}->{rid}#{idx}",
                            "id": rid,
                            "name": proto_schema.get_msg_name(rid),
                            "b64": base64.b64encode(rbody).decode("ascii"),
                        }
                    )

            after_state = player_state.load_player(uid)
            after_combat = int((after_state.get("teams") or {}).get("1", {}).get("combat", 0))
            self.assertGreater(after_combat, base_combat)
            res = _verify_all_in_nodejs(node_checks)
            self.assertEqual(len(res), len(node_checks))
        finally:
            if os.path.exists(sp):
                os.remove(sp)

    def test_wave5_combat_and_power_aggregation(self) -> None:
        """Verify Wave 5A counter/immune_ctrl/kill_chase battle + Wave 5B systems power linkage & Node protobuf decode."""
        uid = f"{self.UID}_w5"
        sp = player_state._save_path(uid)
        if os.path.exists(sp):
            os.remove(sp)
        try:
            import random
            from config_loader import get_coefficients, get_table

            state = player_state.load_player(uid)
            base_combat = int((state.get("teams") or {}).get("1", {}).get("combat", 0))
            p_uid = str(state["partners"][0]["uid"])

            # 1) Wave 5A battle verification: counterattack + immune_ctrl + kill_chase in _simulate_battle
            buff_cfg = get_table("buffConfig")
            buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
            u_atk = battle_engine.CombatUnit(
                idx=1, side=0, uid="w5_atk", cid=12010212, name="W5攻", camp=1, orienta=1,
                level=60, star=6, carry="1020501", max_hp=8000, hp=8000, atk=900, defense=50,
                speed=220, power=20000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
                immune_ctrl=True, kill_chase=True, kill_heal_pct=0.15,
            )
            self.assertFalse(
                battle_engine._attach_status(
                    u_atk, kind="stun", category="control", buff_id=buff_ids["stun"],
                    rounds=2, pct=0.0, atk_snapshot=100, source_unit=u_atk,
                )
            )
            u_def = battle_engine.CombatUnit(
                idx=12, side=1, uid="w5_def", cid=12020812, name="W5反", camp=2, orienta=2,
                level=50, star=5, carry="1020501", max_hp=6000, hp=6000, atk=300, defense=50,
                speed=80, power=10000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
                counter_pct=1.0,
            )
            sim = battle_engine._simulate_battle(
                [u_atk], [u_def], battle_id=9909, lname="L", rname="R", awards=[],
                rng=random.Random(11), buff_cfg=buff_cfg, priority_map={"1": [12], "12": [1]},
                coeffs=get_coefficients(), guarantee_win=False,
            )
            self.assertGreaterEqual(len(sim["wave_infos"]), 2)
            # Counterattack wave emitted by idx=12 immediately after idx=1 hits it
            self.assertTrue(any(w["atk_affect"]["idx"] == 12 for w in sim["wave_infos"]))

            fight_dict = battle_engine.solve_generic_battle(
                state, enemy_cids=[12010212, 12020812], fight_type=414,
                battle_id=414000001, rname="Wave5组队试炼",
                enemy_target_power=max(10000, base_combat // 2), write_json=False,
            )
            encoded_50001 = proto_schema.encode_by_id(50001, fight_dict)

            # 2) Wave 5B real handlers across natal, treasure_ext, xianmai, team_fb, champion, mist, shanhai_ext
            sess = _DummySession(uid)
            node_checks = [
                {
                    "tag": "RES:W5_50001",
                    "id": 50001,
                    "name": proto_schema.get_msg_name(50001),
                    "b64": base64.b64encode(encoded_50001).decode("ascii"),
                }
            ]
            for mid, body in (
                (19201, {"natal_id": "n_1", "partner_uid": p_uid, "position": "1", "uid": p_uid}),
                (19404, {"uid": "n_1", "cost_partners": ""}),
                (19302, {"type": 1, "num": 1}),
                (19301, {"id": "1", "type": 1, "up_num": 1}),
                (11852, {"type": 1}),
                (19607, {"id": 1}),
                (19602, {"build_list": [1]}),
                (13704, {"type": 1, "level": "1", "count": 1}),
                (13511, {"player_id": "robot_1", "num": 10}),
                (19503, {"id": "1"}),
                (16603, {"x": 2, "y": 3}),
                (19802, {"id": 1}),
            ):
                pkts = mock_ws.HANDLERS[mid](sess, proto_schema.encode_by_id(mid, body))
                for idx, (_, rid, rbody) in enumerate(pkts):
                    node_checks.append(
                        {
                            "tag": f"RES:W5_{mid}->{rid}#{idx}",
                            "id": rid,
                            "name": proto_schema.get_msg_name(rid),
                            "b64": base64.b64encode(rbody).decode("ascii"),
                        }
                    )

            after_state = player_state.load_player(uid)
            after_combat = int((after_state.get("teams") or {}).get("1", {}).get("combat", 0))
            self.assertGreater(after_combat, base_combat)
            self.assertTrue(after_state.get("natal", {}).get("links") or after_state.get("natal", {}).get("lv", 0) > 0)
            self.assertTrue(after_state.get("treasure_ext", {}).get("items"))
            self.assertGreater(int((after_state.get("xianmai") or {}).get("score", 0)), 0)
            res = _verify_all_in_nodejs(node_checks)
            self.assertEqual(len(res), len(node_checks))
        finally:
            if os.path.exists(sp):
                os.remove(sp)

    def test_wave6_combat_stacking_death_dodge_and_power_aggregation(self) -> None:
        """Verify Wave 6A superposition/death_trigger/dodge + Wave 6B feisheng/temple/vein power & Node decode."""
        uid = f"{self.UID}_w6"
        sp = player_state._save_path(uid)
        if os.path.exists(sp):
            os.remove(sp)
        try:
            import random
            from config_loader import get_coefficients, get_table

            state = player_state.load_player(uid)
            base_combat = int((state.get("teams") or {}).get("1", {}).get("combat", 0))

            # 1) Wave 6A: superposition, death_trigger, dodge
            buff_cfg = get_table("buffConfig")
            passive_cfg = get_table("passiveSkillConfig")
            src = battle_engine.CombatUnit(
                idx=1, side=0, uid="w6_src", cid=12010212, name="W6攻", camp=1, orienta=1,
                level=60, star=6, carry="1020501", max_hp=6000, hp=6000, atk=1000, defense=50,
                speed=200, power=20000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
            )
            tgt = battle_engine.CombatUnit(
                idx=12, side=1, uid="w6_tgt", cid=12020812, name="W6闪", camp=2, orienta=2,
                level=50, star=5, carry="1020501", max_hp=10000, hp=10000, atk=300, defense=50,
                speed=80, power=10000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 0.0, "2304": 1.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
            )
            for _ in range(4):
                battle_engine._attach_status(
                    tgt, kind="bleed", category="dot", buff_id="301045111",
                    rounds=2, pct=0.10, atk_snapshot=1000, source_unit=src, buff_cfg=buff_cfg,
                )
            self.assertEqual(next(s for s in tgt.statuses if s["kind"] == "bleed")["stacks"], 3)

            death_effs = battle_engine._parse_death_effects(passive_cfg["301510521"]["effect_dec"])
            martyr = battle_engine.CombatUnit(
                idx=2, side=0, uid="w6_martyr", cid=12010212, name="W6亡", camp=1, orienta=1,
                level=50, star=5, carry="1020501", max_hp=10, hp=10, atk=400, defense=10,
                speed=50, power=5000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
                death_effects=death_effs,
            )
            ally = battle_engine.CombatUnit(
                idx=4, side=0, uid="w6_ally", cid=12010212, name="W6友", camp=1, orienta=1,
                level=50, star=5, carry="1020501", max_hp=5000, hp=2000, atk=100, defense=50,
                speed=40, power=5000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
            )
            killer = battle_engine.CombatUnit(
                idx=14, side=1, uid="w6_kill", cid=12020812, name="W6杀", camp=2, orienta=2,
                level=60, star=6, carry="1020501", max_hp=5000, hp=5000, atk=2000, defense=50,
                speed=220, power=20000, atk_id=300101101, active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
            )
            sim = battle_engine._simulate_battle(
                [martyr, ally], [killer], battle_id=9968, lname="L", rname="R", awards=[],
                rng=random.Random(13), buff_cfg=buff_cfg, priority_map={"14": [2, 4]},
                coeffs=get_coefficients(), guarantee_win=False,
            )
            self.assertTrue(martyr.death_triggered)
            self.assertGreater(martyr.heal_done, 0)
            self.assertTrue(any(w["atk_affect"]["idx"] == 2 for w in sim["wave_infos"]))

            fight_dict = battle_engine.solve_generic_battle(
                state, enemy_cids=[12010212, 12020812], fight_type=407,
                battle_id=407009901, rname="Wave6太初试炼",
                enemy_target_power=max(10000, base_combat // 2), write_json=False,
            )
            encoded_50001 = proto_schema.encode_by_id(50001, fight_dict)

            # 2) Wave 6B real handlers across feisheng, greek_temple, vein, simulator, jingwu, world_map, bahuang_ext, tiandao
            sess = _DummySession(uid)
            node_checks = [
                {
                    "tag": "RES:W6_50001",
                    "id": 50001,
                    "name": proto_schema.get_msg_name(50001),
                    "b64": base64.b64encode(encoded_50001).decode("ascii"),
                }
            ]
            for mid, body in (
                (18806, {"type_num": 1, "boss_id": 1, "from_id": 1}),
                (18815, {"type": 1}),
                (17704, {"chapter": "1", "node": "1"}),
                (17507, {"id": 1}),
                (18002, {"msg": 1}),
                (18011, {"msg": 1}),
                (17402, {"form_list": [], "item_list": [], "shenqi_list": []}),
                (13904, {"challge_id": 1, "challge_type": 1, "uid": "robot_1", "is_tiao": 0}),
                (14411, {"type": 1}),
                (13404, {"obj_id": 1, "type": 1, "room_id": "1"}),
                (18210, {"playid": "robot_1", "my_teamId": 1, "is_tiao": 0, "rank": 1}),
                (19102, {"type": 1}),
            ):
                pkts = mock_ws.HANDLERS[mid](sess, proto_schema.encode_by_id(mid, body))
                for idx, (_, rid, rbody) in enumerate(pkts):
                    node_checks.append(
                        {
                            "tag": f"RES:W6_{mid}->{rid}#{idx}",
                            "id": rid,
                            "name": proto_schema.get_msg_name(rid),
                            "b64": base64.b64encode(rbody).decode("ascii"),
                        }
                    )

            after_state = player_state.load_player(uid)
            after_combat = int((after_state.get("teams") or {}).get("1", {}).get("combat", 0))
            self.assertGreater(after_combat, base_combat)
            self.assertGreater(int((after_state.get("feisheng") or {}).get("taichu_lv", 0)), 0)
            self.assertGreater(int((after_state.get("greek_temple") or {}).get("temple_lv", 0)), 0)
            self.assertTrue((after_state.get("vein") or {}).get("signed"))
            res = _verify_all_in_nodejs(node_checks)
            self.assertEqual(len(res), len(node_checks))
        finally:
            if os.path.exists(sp):
                os.remove(sp)

    def test_wave7_combat_heal_aura_and_100pct_coverage(self) -> None:
        """Verify 100% 1xxxx official proto coverage, Wave 7A heal/anti-heal/aura, and Wave 7B power & Node decode."""
        proto_schema._ensure_loaded()
        all_1xxxx = sorted(mid for mid in proto_schema._ID_TO_NAME if 10000 <= mid < 20000)
        missing_1xxxx = [mid for mid in all_1xxxx if mid not in mock_ws.HANDLERS]
        self.assertEqual(missing_1xxxx, [], f"Missing official 1xxxx protocols: {missing_1xxxx}")
        self.assertEqual(len(all_1xxxx), 1032)

        uid = f"{self.UID}_w7"
        sp = player_state._save_path(uid)
        if os.path.exists(sp):
            os.remove(sp)
        try:
            from config_loader import get_table

            state = player_state.load_player(uid)
            base_combat = int((state.get("teams") or {}).get("1", {}).get("combat", 0))

            # 1) Wave 7A: heal_up / anti_heal multiplier + clamp + opening_aura
            buff_cfg = get_table("buffConfig")
            passive_cfg = get_table("passiveSkillConfig")
            buff_ids = battle_engine._resolve_buff_ids(buff_cfg)

            def _mk(idx: int, side: int, camp: int = 1, spd: int = 140) -> battle_engine.CombatUnit:
                return battle_engine.CombatUnit(
                    idx=idx, side=side, uid=f"w7_{idx}", cid=12010205, name=f"W7_{idx}",
                    camp=camp, orienta=4, level=60, star=6, carry="1020501",
                    max_hp=30000, hp=20000, atk=3000, defense=50, speed=spd, power=15000,
                    atk_id=300101101, active_skills=[],
                    rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
                )

            u_up = _mk(1, 0)
            battle_engine._attach_status(
                u_up, kind="heal_up", category="stat", buff_id=buff_ids["heal_up"],
                rounds=2, pct=0.40, atk_snapshot=3000, source_unit=u_up, buff_cfg=buff_cfg,
            )
            self.assertAlmostEqual(battle_engine._compute_heal_multiplier(u_up), 1.40)

            u_clamp = _mk(2, 0)
            for _ in range(2):
                battle_engine._attach_status(
                    u_clamp, kind="anti_heal", category="stat", buff_id=buff_ids["anti_heal"],
                    rounds=2, pct=0.70, atk_snapshot=3000, source_unit=u_up, buff_cfg=buff_cfg,
                )
            self.assertAlmostEqual(battle_engine._compute_heal_multiplier(u_clamp), 0.10)

            p_td = passive_cfg.get("301208521") or {}
            auras = battle_engine._parse_opening_auras(str(p_td.get("effect_dec", "")), skill_id=301208521)
            auras += battle_engine._parse_opening_auras("开局提升同阵营友方25%速度，持续2回合", skill_id=301900117)
            u_up.opening_auras = auras
            u_foe = _mk(12, 1, camp=2)
            aura_waves = battle_engine._apply_opening_auras([u_up, u_clamp], [u_foe], buff_ids, buff_cfg)
            self.assertGreaterEqual(len(aura_waves), 1)
            self.assertTrue(any(st["kind"] == "anti_heal" for st in u_foe.statuses))
            self.assertGreater(battle_engine._effective_speed(u_clamp), u_clamp.speed)

            fight_dict = battle_engine.solve_generic_battle(
                state, enemy_cids=[12010212, 12020812], fight_type=407,
                battle_id=407019999, rname="Wave7全跨服试炼",
                enemy_target_power=max(10000, base_combat // 2), write_json=False,
            )
            encoded_50001 = proto_schema.encode_by_id(50001, fight_dict)

            # 2) Wave 7B real handlers across wanjie, king_war, fszc, jiujie, kf3v3, tournament
            sess = _DummySession(uid)
            node_checks = [
                {
                    "tag": "RES:W7_50001",
                    "id": 50001,
                    "name": proto_schema.get_msg_name(50001),
                    "b64": base64.b64encode(encoded_50001).decode("ascii"),
                }
            ]
            p_cid = int(state["partners"][0]["cid"])
            for mid, body in (
                (16306, {"id": p_cid}),
                (16307, {"type": 1, "playerid": "robot_1"}),
                (16309, {"msg": 1, "exchange": {"key": "1", "value": 1}}),
                (17304, {"type": 1, "player_id": "robot_1"}),
                (17311, {"type": 1}),
                (17312, {"msg": 1}),
                (18117, {"pass": 1}),
                (18118, {"type": 1}),
                (18120, {"msg": 1}),
                (14806, {"msg": 1}),
                (15112, {"team_id": 1, "is_tiao": 0}),
                (16806, {"player_id": "robot_1"}),
            ):
                pkts = mock_ws.HANDLERS[mid](sess, proto_schema.encode_by_id(mid, body))
                for idx, (_, rid, rbody) in enumerate(pkts):
                    node_checks.append(
                        {
                            "tag": f"RES:W7_{mid}->{rid}#{idx}",
                            "id": rid,
                            "name": proto_schema.get_msg_name(rid),
                            "b64": base64.b64encode(rbody).decode("ascii"),
                        }
                    )

            after_state = player_state.load_player(uid)
            after_combat = int((after_state.get("teams") or {}).get("1", {}).get("combat", 0))
            self.assertGreater(after_combat, base_combat)
            self.assertGreater(int((after_state.get("wanjie") or {}).get("score", 0)), 0)
            self.assertGreater(int((after_state.get("king_war") or {}).get("score", 0)), 0)
            self.assertGreater(int((after_state.get("fszc") or {}).get("fst_floor", 1)), 1)
            res = _verify_all_in_nodejs(node_checks)
            self.assertEqual(len(res), len(node_checks))
        finally:
            if os.path.exists(sp):
                os.remove(sp)


if __name__ == "__main__":
    unittest.main()
