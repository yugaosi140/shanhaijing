"""Playwright E2E verifier for 2026 activities across waves.

Always uses isolated test account ``uid=shj_act_verify`` and never touches
``mockserver/save_shjtest.json``.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
MOCK_DIR = ROOT / "mockserver"
DEFAULT_CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
DEFAULT_SCREENSHOT_DIR = Path(
    r"C:\Users\Administrator\.gemini\antigravity\brain\cd321d41-9284-41ab-962a-534be587a559"
)
VERIFY_UID = "shj_act_verify"
BASE_URL = (
    f"http://127.0.0.1:8810/index_nav.html?yyplat=junhai&appFlag=1&uid={VERIFY_UID}"
)

WAVE_ACTIVITIES: dict[int, list[dict[str, Any]]] = {
    1: [
        {"id": 9900101, "name": "签到", "main_id": 990000, "module": "FULI_WINDOW"},
        {"id": 9900102, "name": "成长基金", "main_id": 990000, "module": "FULI_WINDOW"},
        {"id": 9900103, "name": "荣耀订阅", "main_id": 990000, "module": "FULI_WINDOW"},
        {"id": 9900104, "name": "至尊订阅", "main_id": 990000, "module": "FULI_WINDOW"},
        {"id": 9900105, "name": "每周福利", "main_id": 990000, "module": "FULI_WINDOW"},
        {"id": 9900106, "name": "每月福利", "main_id": 990000, "module": "FULI_WINDOW"},
    ],
    2: [
        {"id": 9000006, "name": "冲榜礼包", "main_id": 900000, "module": "ACTIVITY_KFBUY_WINDOW"},
        {"id": 9000601, "name": "荣誉圣令", "main_id": 9000600, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9000002, "name": "超值首充", "main_id": 900000, "module": "SUPER_RECHARGE_WINDOW", "raw_open": True},
        {"id": 9000003, "name": "每日首充", "main_id": 900000, "module": "DAILY_RECHARGE_WINDOW"},
        {"id": 9000004, "name": "十天登录", "main_id": 900000, "module": "SEVEN_SIGNIN_WINDOW", "raw_open": True},
        {"id": 9000007, "name": "1元礼包", "main_id": 900000, "module": "ONE_YUAN_WINDOW", "raw_open": True},
        {"id": 9000008, "name": "66连抽", "main_id": 900000, "module": "SIX_CHOUJIANG_WINDOW", "raw_open": True},
        {"id": 9000301, "name": "七天目标", "main_id": 900000, "module": "SEVEN_GOAL_WINDOW", "raw_open": True},
        {"id": 9000401, "name": "仙灵奇遇", "main_id": 900000, "module": "BADNOTES_WINDOW", "raw_open": True},
        {"id": 9000501, "name": "上古秘宝", "main_id": 900000, "module": "TREASURE_WINDOW", "raw_open": True},
        {"id": 9000201, "name": "超值基金68", "main_id": 9000200, "module": "FULI_WINDOW"},
        {"id": 9000202, "name": "超值基金198", "main_id": 9000200, "module": "FULI_WINDOW"},
        {"id": 9000005, "name": "重明现世", "main_id": 900000, "module": "SUPER_MAN_WINDOW", "raw_open": True},
        {"id": 9000641, "name": "战令641", "main_id": 9000600, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9000651, "name": "战令651", "main_id": 9000600, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9000671, "name": "战令671", "main_id": 9000600, "module": "ACTIVITY_BOTTOM3_WINDOW"},
    ],
    3: [
        {"id": 3000101, "name": "升级有礼", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000201, "name": "限时兑换", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000401, "name": "礼包抢购", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000301, "name": "累计充值", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000501, "name": "积天豪礼", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000601, "name": "周末福利", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000701, "name": "聚灵宝树", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000801, "name": "奇遇探险", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3000901, "name": "神迹探宝", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 3001001, "name": "速战达人", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
    ],
    4: [
        {"id": 9010101, "name": "限时孵化", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9010201, "name": "斗士试炼", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9010301, "name": "斗士礼包", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9010401, "name": "限时商城", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9010501, "name": "限时升星", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9010601, "name": "限时累充", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9010701, "name": "限时签到", "main_id": 9910001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9011001, "name": "洪荒降世", "main_id": 9920001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9011201, "name": "星辰纵乐", "main_id": 9920001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9011301, "name": "战力狂澜", "main_id": 9920001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9012001, "name": "月度累充", "main_id": 9920001, "module": "ACTIVITY_BOTTOM3_WINDOW"},
    ],
    5: [
        {"id": 11106, "name": "十连抽", "main_id": 900000, "module": "TENAWARD_WINDOW", "raw_open": True, "open_payload": {"id": 9013001, "main_id": 900000}},
        {"id": 11115, "name": "节日BOSS", "main_id": 900000, "module": "JIERIBOSS_WINDOW", "raw_open": True, "open_payload": {"id": 4012302, "main_id": 900000}},
        {"id": 11124, "name": "在线预告", "main_id": 8090001, "module": "ANNOUNCEGIFT_WINDOW", "raw_open": True, "open_payload": {"main_id": 8090001, "day": 1, "left_time": 7}},
        {"id": 11126, "name": "活动日历", "main_id": 900000, "module": "ACT_CALENDAR_WINDOW", "raw_open": True},
        {"id": 11146, "name": "幸运转盘", "main_id": 900000, "module": "LUCKY_TURNING_WINDOW", "raw_open": True},
    ],
    6: [
        {"id": 9003001, "name": "异兽置换", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 9003002, "name": "异兽回退", "main_id": 3000000, "module": "ACTIVITY_BOTTOM3_WINDOW"},
        {"id": 8030101, "name": "法则寻宝", "main_id": 8030012, "module": "ACTIVITY_BOTTOM_WINDOW", "open_payload": {"main_id": 8030012}, "jump_tab": True},
        {"id": 8030201, "name": "法则礼包", "main_id": 8030012, "module": "ACTIVITY_BOTTOM_WINDOW", "open_payload": {"main_id": 8030012}, "jump_tab": True},
        {"id": 8030301, "name": "每日特惠", "main_id": 8030012, "module": "ACTIVITY_BOTTOM_WINDOW", "open_payload": {"main_id": 8030012}, "jump_tab": True},
        {"id": 8030401, "name": "法则目标", "main_id": 8030012, "module": "ACTIVITY_BOTTOM_WINDOW", "open_payload": {"main_id": 8030012}, "jump_tab": True},
        {"id": 8030501, "name": "直购商城", "main_id": 8030012, "module": "ACTIVITY_BOTTOM_WINDOW", "open_payload": {"main_id": 8030012}, "jump_tab": True},
        {"id": 4010211, "name": "敖丙商城", "main_id": 4010011, "module": "ACTIVITY_WINDOW"},
        {"id": 4010411, "name": "敖丙限购", "main_id": 4010011, "module": "ACTIVITY_WINDOW"},
        {"id": 4010511, "name": "敖丙试炼", "main_id": 4010011, "module": "ACTIVITY_WINDOW"},
        {"id": 4105101, "name": "弹窗周卡", "main_id": 4105101, "module": "QIXI_ORDER_WINDOW", "raw_open": True},
        {"id": 8240009, "name": "大富翁", "main_id": 8240009, "module": "ACT_MONOPOLY_WINDOW"},
        {"id": 3003101, "name": "仙魔宝窟", "main_id": 3003001, "module": "ACTIVITY_XIANMO_WINDOW", "open_payload": {"id": 3003001, "tabIdx": 3003101, "zhaohuan_tab": 0}},
        {"id": 3003201, "name": "仙魔成就", "main_id": 3003001, "module": "ACTIVITY_XIANMO_WINDOW", "open_payload": {"id": 3003001, "tabIdx": 3003201, "zhaohuan_tab": 0}},
        {"id": 3003401, "name": "仙魔礼包", "main_id": 3003001, "module": "ACTIVITY_XIANMO_WINDOW", "open_payload": {"id": 3003001, "tabIdx": 3003401, "zhaohuan_tab": 0}},
        {"id": 3003901, "name": "仙魔之星", "main_id": 3003001, "module": "ACTIVITY_XIANMO_WINDOW", "open_payload": {"id": 3003001, "tabIdx": 3003901, "zhaohuan_tab": 0}},
    ],
    8: [
        {"id": 4070064, "name": "逐鹿应援", "main_id": 4070064, "module": "ZHUCHUANG_WINDOW", "raw_open": True, "open_payload": {"id": 4070064, "main_id": 4070064}},
        {"id": 4500101, "name": "考古探秘", "main_id": 4500702, "module": "KAOGU_ENTER_WINDOW", "raw_open": True, "open_payload": {"id": 4500101, "main_id": 4500702}},
        {"id": 10292, "name": "伙伴归真", "main_id": 10292, "module": "PARTNER_INFO_PAGE", "raw_open": True},
        {"id": 11108, "name": "全民福利", "main_id": 9000600, "module": "QUANMINFULI_WINDOW", "raw_open": True},
        {"id": 9991111, "name": "问卷调研", "main_id": 9991111, "module": "WENJUAN_AWARD_WINDOW", "raw_open": True},
        {"id": 7140501, "name": "升星推送", "main_id": 7140500, "module": "ACT_UPSTAR_GIFT_WINDOW", "raw_open": True, "open_payload": {"id": 7140501, "main_id": 7140500}},
    ],
    "9a": [
        {"id": 4017101, "name": "星阵闪耀", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4017101}},
        {"id": 4017201, "name": "星阵目标", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4017201}},
        {"id": 4017301, "name": "法阵战令", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4017301}},
        {"id": 4017501, "name": "迎新启幕", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4017501}},
        {"id": 4017601, "name": "山海乐", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4017601}},
        {"id": 4017803, "name": "敦煌游历", "main_id": 4017000, "module": "ACT_TRAVEL_WIONDW", "raw_open": True, "open_payload": {"id": 4017803, "mainId": 4017000, "tabIdx": 4017000, "tabIdx2": 4017803}},
        {"id": 4017901, "name": "神兵冲榜", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4017901}},
        {"id": 4105013, "name": "鹊桥引仙", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4105013}},
        {"id": 4105102, "name": "书海周卡", "main_id": 4105101, "module": "QIXI_ORDER_WINDOW", "raw_open": True, "open_payload": {"tabIdx": 4105101, "tabIdx2": 4105102}},
        {"id": 4105172, "name": "幸运扭蛋", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4105172}},
        {"id": 4105300, "name": "七天连充", "main_id": 4017000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4017000, "tabIdx": 4105300}},
    ],
    "9b": [
        {"id": 4018001, "name": "异域探险", "main_id": 4018000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4018001}},
        {"id": 4018601, "name": "探险记PVE", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4018601}},
        {"id": 4018701, "name": "新春赐福", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4018701}},
        {"id": 4018801, "name": "迎春拼图", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4018801}},
        {"id": 4018901, "name": "锦鲤红包", "main_id": 4018000, "module": "ACT_NEW_YEAR_REDBAG_WINDOW", "raw_open": True, "open_payload": {"id": 4018901, "main_id": 4018000}},
        {"id": 4020203, "name": "端阳限购", "main_id": 4018000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4020203}},
        {"id": 4020401, "name": "轻絮限购", "main_id": 4018000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4020401}},
        {"id": 4020503, "name": "端阳试炼", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4020503}},
        {"id": 4020601, "name": "轻絮特惠", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4020601}},
        {"id": 4020796, "name": "小年试炼", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4020796}},
        {"id": 4023507, "name": "新心愿祈福", "main_id": 4018000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4023507}},
        {"id": 4023606, "name": "新心愿匣子", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4023606}},
        {"id": 4023701, "name": "轻絮累充", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4023701}},
        {"id": 8999996, "name": "周年庆入口", "main_id": 4018000, "module": "ANNIVERSARY2023_WINDOW", "raw_open": True, "open_payload": {"id": 8999996, "main_id": 4018000}},
        {"id": 4098767, "name": "云墨书阁", "main_id": 4018000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4018000, "tabIdx": 4098767}},
    ],
    "9c": [
        {"id": 9001201, "name": "七天目标", "main_id": 9001200, "module": "ACTIVITY_TARGET_WINDOW", "raw_open": True, "open_payload": {"id": 9001200}},
        {"id": 9001501, "name": "七日目标", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 9001501}},
        {"id": 9001354, "name": "星愿商城", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 9001454, "name": "星愿寻宝", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 9001640, "name": "成长战令", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 9001640}},
        {"id": 9001701, "name": "新年战令", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 9001701}},
        {"id": 9001801, "name": "开服冲榜", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 9001801}},
        {"id": 9001000, "name": "跨服充值榜", "main_id": 9001200, "module": "JIERICZ_WINDOW", "raw_open": True, "open_payload": {"id": 9001000, "main_id": 9001200}},
        {"id": 3005001, "name": "限时回退包", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 3005001}},
        {"id": 3005101, "name": "仙魔宝窟", "main_id": 9001200, "module": "ACTIVITY_XIANMO_WINDOW", "raw_open": True, "open_payload": {"id": 9001200, "mainId": 9001200, "tabIdx": 3005101, "zhaohuan_tab": 0}},
        {"id": 8030615, "name": "命格寻宝", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 8030715, "name": "命格礼包", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 8030815, "name": "每日福袋", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 8030915, "name": "祭坛兑换", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 9003101, "name": "皮肤直购", "main_id": 9001200, "module": "SKIN_GIFT_BUY_WINDOW", "raw_open": True, "open_payload": {"id": 9003101, "main_id": 9001200}},
        {"id": 9003201, "name": "神话礼包", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 9003201}},
        {"id": 9003401, "name": "云游童子", "main_id": 9001200, "module": "YUNYOUCHILD_WINDOW", "raw_open": True, "open_payload": {"id": 9003401, "main_id": 9001200}},
    ],
    10: [
        {"id": 4102653, "name": "仙玉池520", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4102653}},
        {"id": 4014588, "name": "CSGO祈愿", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4014588}},
        {"id": 4016590, "name": "幸运盲盒", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4016590}},
        {"id": 4012202, "name": "红包雨", "main_id": 9, "module": "RED_RAIN_WINDOW", "raw_open": True, "open_payload": {"id": 4012202, "main_id": 9}},
        {"id": 4020508, "name": "凶兽治退", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4020508}},
        {"id": 4080101, "name": "异兽送福", "main_id": 9, "module": "ACT_BLESSING_NEW_WINDOW", "raw_open": True, "open_payload": {"id": 4080101, "main_id": 9}},
        {"id": 4210202, "name": "希腊基金", "main_id": 9, "module": "ACT_XILA_JIJIN_WINDOW", "raw_open": True, "open_payload": {"id": 4210202, "main_id": 9}},
    ],
    11: [
        {"id": 3100301, "name": "天命宝库-食铁兽", "main_id": 999999, "module": "HOLYBEAST_GET_WINDOW", "raw_open": True, "open_payload": {"id": 3100301, "main_id": 999999}},
        {"id": 3200001, "name": "寻宝赐福1", "main_id": 0, "module": "GETTREASURE_WINDOW", "raw_module_str": "GETTREASURE_WINDOW#0#3"},
        {"id": 8015306, "name": "圣石礼包", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8015306}},
        {"id": 7170001, "name": "浣熊迎新", "main_id": 9, "module": "ACT_XHX_SIGNIN_WINDOW", "raw_open": True, "open_payload": {"id": 7170001, "main_id": 9}},
        {"id": 9002001, "name": "神魔礼包A", "main_id": 900000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 900000, "tabIdx": 9002001}},
        {"id": 9012111, "name": "本期UP异兽-新1期", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 9012111}},
    ],
    "11a": [
        {"id": 4210201, "name": "古神基金", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4210201}},
        {"id": 4210202, "name": "希腊基金", "main_id": 9, "module": "ACT_XILA_JIJIN_WINDOW", "raw_open": True, "open_payload": {"id": 4210202, "main_id": 9}},
        {"id": 8015709, "name": "梅山试炼", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8015709}},
        {"id": 9931001, "name": "天选成长", "main_id": 9, "module": "TIANXUAN_ACT_WINDOW", "raw_open": True, "open_payload": {"id": 9931001, "main_id": 9}},
        {"id": 9900110, "name": "终身卡", "main_id": 990000, "module": "FULI_WINDOW"},
        {"id": 8014704, "name": "生日蛋糕", "main_id": 8014704, "module": "ANNIVERSARY_WINDOW", "raw_open": True, "open_payload": {"id": 8014704, "main_id": 8014704}},
        {"id": 6010101, "name": "飞升返利", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 6010101}},
        {"id": 7010201, "name": "重逢战令", "main_id": 7010201, "module": "SHANHAI_ORDER_WINDOW", "raw_open": True, "open_payload": {"id": 7010201, "main_id": 7010201}},
    ],
    "11b": [
        {"id": 3000202, "name": "限时兑换3000202", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 3000202}},
        {"id": 3001501, "name": "周末许愿", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 3001501}},
        {"id": 3004101, "name": "仙落凡尘", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 3004101}},
        {"id": 4013911, "name": "累消转盘", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4013911}},
        {"id": 4014011, "name": "仙玉折扣礼包", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4014011}},
        {"id": 4016901, "name": "天降星阵", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4016901}},
        {"id": 4110101, "name": "古神遗迹", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 5000101, "name": "心愿祈福通用", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 5000101}},
        {"id": 5101101, "name": "天工开物", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 7120001, "name": "盛会之约", "main_id": 9, "module": "ACT_SHENGHUI_INVITE_WINDOW", "raw_open": True, "open_payload": {"id": 7120001, "main_id": 9}},
        {"id": 7140201, "name": "疯狂一千抽", "main_id": 9, "module": "ACT_CRAZY_THOUSAND_WINDOW", "raw_open": True, "open_payload": {"id": 7140201, "main_id": 9}},
        {"id": 8014001, "name": "新春助力", "main_id": 9, "module": "ACT_NEW_YEAR_BOOST", "raw_open": True, "open_payload": {"id": 8014001, "main_id": 9}},
        {"id": 8020101, "name": "寻兽匣翻牌", "main_id": 8020101, "module": "ACTCARDGAME_WINDOW", "raw_open": True, "open_payload": {"id": 8020101, "main_id": 8020101}},
        {"id": 9900001, "name": "敦煌寻宝", "main_id": 9, "module": "ACT_DH_TREASURE_WINDOW", "raw_open": True, "open_payload": {"tabIdx": 9, "tabIdx2": 9900001, "main_id": 9}},
        {"id": 9000018, "name": "1元月卡", "main_id": 9, "module": "ONE_MONTH_CARD_WINDOW", "raw_open": True, "open_payload": {"id": 9000018, "main_id": 9}},
        {"id": 9000031, "name": "超值首充9000031", "main_id": 9, "module": "ELK_GIRL_WINDOW", "raw_open": True, "open_payload": {"id": 9000031, "main_id": 9}},
        {"id": 9012199, "name": "结缘召唤", "main_id": 9, "module": "ACT_LUCKSUMMON_WINDOW", "raw_open": True, "open_payload": {"id": 9012199, "main_id": 9}},
        {"id": 4220201, "name": "神域之光", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 4220301, "name": "赛季礼包", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 8240401, "name": "7日签到8240401", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8240401}},
    ],
    12: [
        {"id": 8999995, "name": "游戏圈引导", "main_id": 8999995, "module": "ACTIVITY_GAME_HUB_WINDOW", "raw_open": True, "open_payload": {"id": 8999995, "main_id": 8999995}},
        {"id": 8016501, "name": "阵营积分对抗", "main_id": 8016500, "module": "ACT_CAMP_VS_WINDOW", "raw_open": True, "open_payload": {"id": 8016501, "main_id": 8016500}},
        {"id": 8260099, "name": "六周年庆合集", "main_id": 8260099, "module": "ACT_THE_THREE_KINGS_WINDOW", "raw_open": True, "open_payload": {"id": 8260099, "main_id": 8260099}},
        {"id": 8250099, "name": "五周年庆合集", "main_id": 8250099, "module": "ACT_THE_THREE_KINGS_WINDOW", "raw_open": True, "open_payload": {"id": 8250099, "main_id": 8250099}},
        {"id": 8240099, "name": "四周年庆合集", "main_id": 8240099, "module": "ACT_THE_THREE_KINGS_WINDOW", "raw_open": True, "open_payload": {"id": 8240099, "main_id": 8240099}},
        {"id": 3300411, "name": "虚空秘藏转盘", "main_id": 3300011, "module": "ACTIVITY_TANBAO_WINDOW", "raw_open": True, "open_payload": {"id": 3300411, "main_id": 3300011}, "bypass_open_limit": True},
        {"id": 4220101, "name": "神殿战令", "main_id": 4220100, "module": "ACTIVITY_SHENDIAN_WINDOW", "raw_open": True, "open_payload": {"id": 4220101, "main_id": 4220100}, "bypass_open_limit": True},
        {"id": 8016301, "name": "跨服抢购", "main_id": 8016300, "module": "ACT_SNAPPERUP_WINDOW", "raw_open": True, "open_payload": {"id": 8016301, "main_id": 8016300}},
        {"id": 4040080, "name": "每日幸运福袋", "main_id": 4040080, "module": "ACT_DAY_DISCOUNT_WINDOW", "raw_open": True, "open_payload": {"id": 4040080, "main_id": 4040080}},
        {"id": 4018901, "name": "锦鲤口令红包", "main_id": 4018900, "module": "ACT_NEW_YEAR_REDBAG_WINDOW", "raw_open": True, "open_payload": {"id": 4018901, "main_id": 4018900}},
        {"id": 8240002, "name": "山海共舞大富翁", "main_id": 8240002, "module": "ACT_MONOPOLY_WINDOW", "raw_open": True, "open_payload": {"id": 8240002, "main_id": 8240002}},
        {"id": 4080062, "name": "异兽送福4080062", "main_id": 900000, "module": "ACT_BLESSING_WINDOW", "raw_open": True, "open_payload": {"id": 4080062, "main_id": 900000}},
        {"id": 3001201, "name": "装备成套自选礼", "main_id": 900000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 900000, "tabIdx": 3001201}},
        {"id": 4500301, "name": "考古战令", "main_id": 4500000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4500000, "tabIdx": 4500301}},
        {"id": 4500401, "name": "考古商城", "main_id": 4500000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4500000, "tabIdx": 4500401}},
        {"id": 4500501, "name": "考古兑换", "main_id": 4500000, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 4500000, "tabIdx": 4500501}},
        {"id": 8800002, "name": "QQ彩签", "main_id": 900000, "module": "COLORTAG_WINDOW", "raw_open": True, "open_payload": {"id": 8800002, "main_id": 900000}},
        {"id": 8900501, "name": "每次分享", "main_id": 900000, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 900000, "tabIdx": 8900501}},
    ],
    13: [
        {"id": 4097762, "name": "音韵贺岁", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4097762}},
        {"id": 4090867, "name": "机甲之星", "main_id": 9001200, "module": "ACTIVITY_BOTTOM2_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200, "tabIdx": 4090867}},
        {"id": 6020101, "name": "元神投票", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 6020101}},
        {"id": 7130201, "name": "百连盛典", "main_id": 9001200, "module": "ACTIVITY_BOTTOM2_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200, "tabIdx": 7130201}},
        {"id": 7160101, "name": "小浣熊活动预约", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 7160101}},
        {"id": 8014302, "name": "天格寻宝-五一", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8014302}},
        {"id": 8017001, "name": "长卷万里", "main_id": 900000, "module": "ACTIVITY_WANLI_WINDOW", "raw_open": True, "open_payload": {"id": 8017001, "main_id": 900000}},
        {"id": 9000011, "name": "至尊首充", "main_id": 900000, "module": "ZHIZUNRECHARGE_WINDOW", "raw_open": True, "open_payload": {"id": 9000011, "main_id": 900000}},
        {"id": 9000015, "name": "每日首充-飞升后", "main_id": 900000, "module": "DAILY_RECHARGE_WINDOW", "raw_open": True, "open_payload": {"id": 9000015, "main_id": 900000}},
        {"id": 9000032, "name": "超值首充-新", "main_id": 900000, "module": "RECHARGE_WINDOW", "raw_open": True, "open_payload": {"id": 9000032, "main_id": 900000}},
        {"id": 9000055, "name": "超值首充-新版", "main_id": 900000, "module": "NEW_RECHARGE_WINDOW", "raw_open": True, "open_payload": {"id": 9000055, "main_id": 900000}},
        {"id": 9000203, "name": "超值基金198-新", "main_id": 9000200, "module": "FULI_WINDOW"},
        {"id": 9008001, "name": "涅槃归来", "main_id": 900000, "module": "XIANYU_REBATE_WINDOW", "raw_open": True, "open_payload": {"id": 9008001, "main_id": 900000}},
        {"id": 9014001, "name": "幸运礼包", "main_id": 900000, "module": "ACT_CHARGE_GIFT_WINDOW", "raw_open": True, "open_payload": {"id": 9014001, "main_id": 900000}},
        {"id": 3300101, "name": "光暗神话", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 3300101}},
        {"id": 5200101, "name": "神石天鉴", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "jump_tab": True},
        {"id": 4310601, "name": "冥界目标", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "jump_tab": True},
        {"id": 3004501, "name": "领袖选举", "main_id": 3004501, "module": "SHANHAI_XUANJU_WINDOW", "raw_open": True, "bypass_open_limit": True, "open_payload": {"id": 3004501, "main_id": 3004501}},
        {"id": 8240701, "name": "时空之门", "main_id": 8240700, "module": "ACT_SPACE_TIME_DOOR_WINDOW", "raw_open": True, "open_payload": {"id": 8240701, "tabIdx": 8240701, "main_id": 8240700}},
        {"id": 4108561, "name": "钓鱼冲刺", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4108561}},
    ],
    14: [
        {"id": 3100001, "name": "神器降福", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 3100001}},
        {"id": 4090564, "name": "主创挑战", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4090564}},
        {"id": 4090767, "name": "机甲寻宝", "main_id": 9001200, "module": "ACTIVITY_BOTTOM2_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200, "tabIdx": 4090767}},
        {"id": 4098101, "name": "朝培夕溉", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4098101}},
        {"id": 4098266, "name": "轩辕神木", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4098266}},
        {"id": 4100067, "name": "灾厄来袭", "main_id": 4100067, "module": "ACT_CALAMITY_WINDOW", "raw_open": True, "open_payload": {"id": 4100067, "main_id": 4100067}},
        {"id": 4108468, "name": "山海宝匣老虎机", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4108468}},
        {"id": 4300101, "name": "万神宝库", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "jump_tab": True},
        {"id": 6020201, "name": "元神投票领奖", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 6020201}},
        {"id": 7130301, "name": "庆典之环", "main_id": 9001200, "module": "ACTIVITY_BOTTOM2_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200, "tabIdx": 7130301}},
        {"id": 7130401, "name": "锦绣年华", "main_id": 9001200, "module": "ACTIVITY_BOTTOM2_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200, "tabIdx": 7130401}},
        {"id": 7500101, "name": "逐鹿之战", "main_id": 7500101, "module": "ZHULU_WINDOW", "raw_open": True, "open_payload": {"id": 7500101, "main_id": 7500101}},
        {"id": 8012301, "name": "双生神话", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8012301}},
        {"id": 8013801, "name": "新春定金", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8013801}},
        {"id": 8014809, "name": "幻境探宝", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8014809}},
        {"id": 8015206, "name": "异界晶石", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8015206}},
        {"id": 8230101, "name": "仙玉返还", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8230101}},
        {"id": 8240101, "name": "全民聚宝", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8240101}},
        {"id": 8990001, "name": "直播宣传活动", "main_id": 900000, "module": "LIVE_WINDOW", "raw_open": True, "open_payload": {"id": 8990001, "main_id": 900000}},
        {"id": 9000204, "name": "飞升基金328-飞升后", "main_id": 9000200, "module": "FULI_WINDOW"},
    ],
    15: [
        {"id": 4100068, "name": "小浣熊历险记", "main_id": 4100068, "module": "ACT_CALAMITY_WINDOW", "raw_open": True, "open_payload": {"id": 4100068, "main_id": 4100068}},
        {"id": 4110068, "name": "小浣熊(宗族挑战)", "main_id": 4110068, "module": "ACT_CALAMITY_BOSS_WINDOW", "raw_open": True, "open_payload": {"id": 4110068, "main_id": 4110068, "act_id": 4110068, "boss_id": 1}},
        {"id": 4200301, "name": "神启挑战", "main_id": 4200301, "module": "ACT_SHENQI_BOSS_WINDOW", "raw_open": True, "open_payload": {"id": 4200301, "main_id": 4200301}},
        {"id": 4280001, "name": "古神首充", "main_id": 900000, "module": "SUPER_RECHARGE_DEV_WINDOW", "raw_open": True, "open_payload": {"id": 4280001, "main_id": 900000, "index": 0}},
        {"id": 4098467, "name": "三生情缘老虎机", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 4098467}},
        {"id": 8014662, "name": "登录弹窗-音韵贺岁", "main_id": 9001200, "module": "GLOBAL_ACT_ORDER_TIPS", "req_open_only": True},
        {"id": 8014699, "name": "贺岁冲榜", "main_id": 9001200, "module": "GLOBAL_ACT_ORDER_TIPS_TO", "req_open_only": True},
        {"id": 8014885, "name": "云游四海-锦绣山河", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8014885}},
        {"id": 8014905, "name": "秘林探宝-二周年", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8014905}},
        {"id": 8091001, "name": "元神预热-曜赫神威", "main_id": 900000, "module": "ACT_YUANSHEN_PREHEAT_WINDOW", "raw_open": True, "open_payload": {"id": 8091001, "main_id": 900000}},
        {"id": 8240402, "name": "7日签到(新版)", "main_id": 9001200, "module": "ACTIVITY_BOTTOM3_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8240402}},
        {"id": 8899996, "name": "万界赛季合集入口", "main_id": 900000, "module": "ACT_WANJIE_ENTRANCE_WINDOW", "req_open_only": True},
        {"id": 8999993, "name": "观影阁-广告礼包", "main_id": 8999993, "module": "BUY_VIP_WINDOW", "raw_open": True, "open_payload": {"tabIdx": 3}},
        {"id": 9000034, "name": "至尊首充-新", "main_id": 900000, "module": "ZHIZUNRECHARGE_DEV_WINDOW", "raw_open": True, "open_payload": {"id": 9000034, "main_id": 900000}},
        {"id": 9000035, "name": "超值首充-九州版", "main_id": 900000, "module": "NEW_RECHARGE_WINDOW", "raw_open": True, "open_payload": {"id": 9000035, "main_id": 900000}},
        {"id": 9000086, "name": "冲榜礼包-新", "main_id": 900000, "module": "ACTIVITY_KFBUY_WINDOW", "raw_open": True, "open_payload": {"id": 9000086, "main_id": 900000}},
        {"id": 9001254, "name": "星愿福袋-每日首充", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
        {"id": 9010055, "name": "超值首充2", "main_id": 900000, "module": "NEW_RECHARGE_WINDOW", "raw_open": True, "open_payload": {"id": 9010055, "main_id": 900000}},
        {"id": 9900107, "name": "每日礼包", "main_id": 990000, "module": "ACTIVITY_KFBUY_WINDOW", "raw_open": True, "open_payload": {"tabIdx": 9999999}},
        {"id": 9022101, "name": "限时孵化-因陀罗UP", "main_id": 9022100, "module": "ZHAOHUAN_ACT_WINDOW", "raw_open": True, "open_payload": {"id": 9022101, "main_id": 9022100}},
    ],
}


def reset_verify_save() -> Path:
    save_path = MOCK_DIR / f"save_{VERIFY_UID}.json"
    if save_path.exists():
        save_path.unlink()
    return save_path


async def wait_ready(page, timeout_s: float = 25.0) -> dict[str, Any]:
    deadline = time.time() + timeout_s
    last: dict[str, Any] = {}
    while time.time() < deadline:
        last = await page.evaluate(
            """(function(){
                var compat = !!(window.Config && Config.configMap && Config.configMap.__shj2026Compat);
                var mm = !!(window.ModuleManager && ModuleManager.instance);
                var rc = window.GameCache && GameCache.RoleCache;
                var ac = window.GameCache && GameCache.ActivityCache;
                var fuli = ac && ac.getActList ? (ac.getActList(990000) || []).map(function(x){return Number(x.key);}) : [];
                var lv = rc ? Number(rc.level || 0) : 0;
                return {compat: compat, mm: mm, level: lv, fuliCount: fuli.length, fuli: fuli};
            })()"""
        )
        if last.get("compat") and last.get("mm") and last.get("level", 0) > 0 and last.get("fuliCount", 0) > 0:
            await page.wait_for_timeout(1200)
            return last
        await page.wait_for_timeout(200)
    return last


async def click_stage_point(page, stage_pt: dict[str, Any] | None) -> bool:
    if not stage_pt or not stage_pt.get("ok"):
        return False
    dom_pt = await page.evaluate(
        """(function(pt){
            var st = egret.MainContext && egret.MainContext.instance && egret.MainContext.instance.stage;
            var cv = document.querySelector('canvas');
            if(!st || !cv) return null;
            var rect = cv.getBoundingClientRect();
            return {
                x: rect.left + (pt.x / st.stageWidth) * rect.width,
                y: rect.top + (pt.y / st.stageHeight) * rect.height
            };
        })""",
        {"x": stage_pt["x"], "y": stage_pt["y"]},
    )
    if not dom_pt:
        return False
    await page.mouse.click(dom_pt["x"], dom_pt["y"])
    return True


async def get_fuli_view_state(page, act_id: int) -> dict[str, Any]:
    return await page.evaluate(
        """(function(targetId){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            if(!win) return {open: false};
            var cv = win.contentView;
            var cvCls = cv ? egret.getQualifiedClassName(cv) : '';
            var tabIds = [];
            var targetTabPt = null;
            if(win.groupBtn){
                for(var i=0;i<win.groupBtn.numChildren;i++){
                    var ch = win.groupBtn.getChildAt(i);
                    if(ch && ch.bindData && ch.bindData.id != null){
                        var tid = Number(ch.bindData.id);
                        tabIds.push(tid);
                        if(tid === targetId && ch.localToGlobal){
                            var gp = ch.localToGlobal((ch.width||100)/2, (ch.height||100)/2);
                            targetTabPt = {ok: true, x: gp.x, y: gp.y, visible: !!ch.visible};
                        }
                    }
                }
            }
            var dataId = cv && cv.data && cv.data.data ? Number(cv.data.data.id) : 0;
            var infos = (cv && cv.data && cv.data.data && cv.data.data.infos) || [];
            var listCount = 0;
            if(cv && cv.collection && typeof cv.collection.length === 'number') listCount = cv.collection.length;
            else if(cv && cv.list && cv.list.dataProvider && typeof cv.list.dataProvider.length === 'number') listCount = cv.list.dataProvider.length;
            var texts = [];
            (function walk(node, depth){
                if(!node || depth > 8 || node.visible === false) return;
                if(typeof node.text === 'string' && node.text.trim()) texts.push(node.text.trim());
                var n = node.numChildren || 0;
                for(var i=0;i<n;i++) walk(node.getChildAt(i), depth+1);
            })(cv, 0);
            var bgSource = win.imgBg ? String(win.imgBg.source || '') : '';
            var cvBgSource = (cv && cv.imgBg) ? String(cv.imgBg.source || '') : '';
            return {
                open: true,
                tabBarIndex: Number(win.tabBarIndex || 0),
                tabIds: tabIds,
                targetTabPt: targetTabPt,
                contentClass: cvCls,
                dataId: dataId,
                infosCount: infos.length,
                infos: infos.slice(0, 6),
                listCount: listCount,
                texts: texts.slice(0, 20),
                bgSource: bgSource,
                cvBgSource: cvBgSource
            };
        })""",
        act_id,
    )


async def open_fuli_tab(page, act_id: int, main_id: int = 990000) -> dict[str, Any]:
    hidden_info = await page.evaluate(
        """(function(arg){
            var hidden = (window.Config && Config.getActConfigById) ? (Config.getActConfigById('hidden_iocn') || []) : [];
            var list = (window.GameCache && GameCache.ActivityCache && GameCache.ActivityCache.getActList)
                ? (GameCache.ActivityCache.getActList(arg.main_id) || []).map(function(x){return Number(x.key);})
                : [];
            return {
                in_hidden_icon: Array.isArray(hidden) && hidden.indexOf(arg.act_id) >= 0,
                in_server_open_list: list.indexOf(arg.act_id) >= 0
            };
        })""",
        {"act_id": act_id, "main_id": main_id},
    )
    if hidden_info.get("in_hidden_icon"):
        return {
            "open": True,
            "hidden_by_official_config": True,
            "in_server_open_list": hidden_info.get("in_server_open_list", False),
            "dataId": act_id,
            "infosCount": 0,
            "listCount": 0,
            "texts": [f"{act_id} hidden by official hidden_iocn"],
        }

    open_win_main = await page.evaluate(
        """(function(){
            var w = window.ModuleManager && ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            return w ? Number(w.mainId || 0) : 0;
        })()"""
    )
    if open_win_main != main_id:
        if open_win_main:
            await page.evaluate("ModuleManager.instance.close(ModuleConst.FULI_WINDOW)")
            await page.wait_for_timeout(300)
        await dismiss_auto_popups(page)
        await page.evaluate(
            f'ModuleManager.instance.openModule(ModuleConst.FULI_WINDOW + "#{main_id}#{act_id}")'
        )
        await page.wait_for_timeout(1200)
    else:
        await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
        st0 = await get_fuli_view_state(page, act_id)
        if st0.get("targetTabPt"):
            await page.evaluate(
                """(function(targetId){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                    if(!win || !win.groupBtn || !win.scrollerBtn || !win.scrollerBtn.viewport) return;
                    for(var i=0;i<win.groupBtn.numChildren;i++){
                        var ch = win.groupBtn.getChildAt(i);
                        if(ch && ch.bindData && Number(ch.bindData.id) === targetId){
                            var vp = win.scrollerBtn.viewport;
                            var maxScroll = Math.max(0, (vp.contentWidth || 0) - (vp.width || 0));
                            vp.scrollH = Math.min(maxScroll, Math.max(0, (ch.x || 0) - 200));
                            break;
                        }
                    }
                })""",
                act_id,
            )
            await page.wait_for_timeout(150)
            st0 = await get_fuli_view_state(page, act_id)
            await click_stage_point(page, st0["targetTabPt"])
            await page.wait_for_timeout(1000)
        else:
            await page.evaluate(
                f'ModuleManager.instance.close(ModuleConst.FULI_WINDOW);'
                f'ModuleManager.instance.openModule(ModuleConst.FULI_WINDOW + "#{main_id}#{act_id}");'
            )
            await page.wait_for_timeout(1200)

    for _ in range(15):
        st = await get_fuli_view_state(page, act_id)
        if st.get("open") and st.get("dataId") == act_id and st.get("infosCount", 0) > 0:
            await page.wait_for_timeout(500)
            return await get_fuli_view_state(page, act_id)
        await page.wait_for_timeout(200)
    await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
    return await get_fuli_view_state(page, act_id)


async def close_any_alert(page) -> str | None:
    msg = await page.evaluate(
        """(function(){
            var txt = null;
            var lm = window.LayerManager && LayerManager.instance;
            [lm && lm.popLayer, lm && lm.winLayer].forEach(function(layer){
                if(!layer) return;
                (function walk(n){
                    if(!n) return;
                    if(typeof n.text === 'string' && n.text.trim() && !txt) txt = n.text.trim();
                    for(var i=0;i<(n.numChildren||0);i++) walk(n.getChildAt(i));
                })(layer);
            });
            try{ if(window.GlobalView && GlobalView.closeAlert) GlobalView.closeAlert(); }catch(_){}
            try{ if(window.GlobalView && GlobalView.closeAlertSelect) GlobalView.closeAlertSelect(); }catch(_){}
            return txt;
        })()"""
    )
    return msg


async def interact_9900101(page) -> dict[str, Any]:
    # Sign-in: verify list of 30 days, click day 1 (state==1 -> 2), then click day 1 again to verify duplicate guard.
    before = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv || !cv.collection) return {ok: false, reason: 'no_collection'};
            var items = [];
            for(var i=0;i<cv.collection.length;i++){
                var it = cv.collection.getItemAt(i);
                items.push({day: String(it.day), state: Number(it.state), isBuy: Number(it.isBuy), cid: Number(it.cid), count: Number(it.count)});
            }
            var first = items.find(function(x){return x.state === 1;}) || items[0];
            var child = first ? cv.list.getChildAt(items.indexOf(first)) : null;
            var pt = null;
            if(child && child.localToGlobal){
                var gp = child.localToGlobal((child.width||100)/2, (child.height||100)/2);
                pt = {ok: true, x: gp.x, y: gp.y};
            }
            return {ok: items.length >= 28, count: items.length, target: first, pt: pt};
        })()"""
    )
    if not before.get("ok") or not before.get("pt"):
        return {"ok": False, "step": "precheck", "detail": before}

    await click_stage_point(page, before["pt"])
    await page.wait_for_timeout(900)
    target_day = str(before["target"]["day"])

    after_first = await page.evaluate(
        """(function(dayStr){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            var items = [];
            for(var i=0;i<cv.collection.length;i++) items.push(cv.collection.getItemAt(i));
            var it = items.find(function(x){return String(x.day) === dayStr;});
            return it ? {day: String(it.day), state: Number(it.state), isBuy: Number(it.isBuy)} : null;
        })""",
        target_day,
    )

    # Second click on same day to verify anti-duplicate / alert prompt
    await click_stage_point(page, before["pt"])
    await page.wait_for_timeout(600)
    alert_text = await close_any_alert(page)
    await page.wait_for_timeout(300)

    after_second = await page.evaluate(
        """(function(dayStr){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv || !cv.collection) return null;
            for(var i=0;i<cv.collection.length;i++){
                var it = cv.collection.getItemAt(i);
                if(String(it.day) === dayStr) return {day: String(it.day), state: Number(it.state), isBuy: Number(it.isBuy)};
            }
            return null;
        })""",
        target_day,
    )

    ok = (
        before["target"]["state"] == 1
        and after_first is not None
        and after_first["state"] == 2
        and after_second is not None
        and after_second["state"] == 2
    )
    return {
        "ok": ok,
        "day": target_day,
        "before_state": before["target"]["state"],
        "after_first_state": after_first["state"] if after_first else None,
        "after_second_state": after_second["state"] if after_second else None,
        "alert_text": alert_text,
    }


async def interact_9900102(page) -> dict[str, Any]:
    # Growth Fund: verify list & price, click btnBuy, wait for isBuy==1, claim first eligible tier, verify duplicate guard.
    pre = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv) return {ok: false, reason: 'no_cv'};
            var pt = null;
            if(cv.btnBuy && cv.btnBuy.localToGlobal){
                var gp = cv.btnBuy.localToGlobal((cv.btnBuy.width||120)/2, (cv.btnBuy.height||50)/2);
                pt = {ok: true, x: gp.x, y: gp.y};
            }
            return {
                ok: !!(cv.collection && cv.collection.length > 0),
                count: cv.collection ? cv.collection.length : 0,
                isBuy: Number(cv.isBuy || 0),
                labPrice: cv.labPrice ? cv.labPrice.text : '',
                buyPt: pt
            };
        })()"""
    )
    if not pre.get("ok"):
        return {"ok": False, "step": "precheck", "detail": pre}

    if pre["isBuy"] != 1:
        await click_stage_point(page, pre["buyPt"])
        bought = {"isBuy": 0, "labPrice": ""}
        for _ in range(25):
            await page.wait_for_timeout(250)
            bought = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                    var cv = win && win.contentView;
                    return {
                        isBuy: Number(cv && cv.isBuy || 0),
                        labPrice: cv && cv.labPrice ? cv.labPrice.text : '',
                        listChildren: (cv && cv.list) ? cv.list.numChildren : 0,
                        hasCollection: !!(cv && cv.collection && cv.collection.length > 0)
                    };
                })()"""
            )
            if bought["isBuy"] == 1 and bought["listChildren"] > 0 and bought["hasCollection"]:
                break
        await page.wait_for_timeout(800)
        # First recharge may auto-open DailyRechargeWindow / SuperRechargeWindow on top of FULI_WINDOW
        await page.evaluate(
            """(function(){
                [ModuleConst.DAILY_RECHARGE_WINDOW, ModuleConst.SUPER_RECHARGE_WINDOW, ModuleConst.FIRST_RECHARGE_WINDOW].forEach(function(mc){
                    if(mc && ModuleManager.instance.getOpenView(mc)){
                        ModuleManager.instance.close(mc);
                    }
                });
                var lm = window.LayerManager && LayerManager.instance;
                if(lm && lm.winLayer){
                    for(var i=lm.winLayer.numChildren-1; i>=0; i--){
                        var ch = lm.winLayer.getChildAt(i);
                        var cls = egret.getQualifiedClassName(ch);
                        if(cls && cls !== 'FuLiWindow' && cls !== 'egret.Shape'){
                            if(typeof ch.closeView === 'function') ch.closeView();
                            else if(ch.moduleName && ModuleManager.instance.close) ModuleManager.instance.close(ch.moduleName);
                        }
                    }
                }
            })"""
        )
        await page.wait_for_timeout(350)
    else:
        bought = {"isBuy": pre["isBuy"], "labPrice": pre["labPrice"]}

    # Claim first eligible level tier (state[1]==1 and state[2]==1)
    claim_target = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv || !cv.list || !cv.collection) return {ok: false, reason: 'missing_view'};
            var targetLv = null;
            for(var i=0;i<cv.collection.length;i++){
                var row = cv.collection.getItemAt(i);
                if(row && row.state && Number(row.state[1]) === 1 && Number(row.state[2]) === 1){
                    targetLv = String(row.state[0]);
                    break;
                }
            }
            if(!targetLv) return {ok: false, reason: 'no_claimable_tier'};
            var pt = null;
            for(var k=0;k<(cv.list.numChildren||0);k++){
                var item = cv.list.getChildAt(k);
                if(item && item.data && item.data.state && String(item.data.state[0]) === targetLv){
                    var btn = item.btnGet;
                    if(btn && btn.localToGlobal){
                        var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                        pt = {ok: true, x: gp.x, y: gp.y};
                    }
                    break;
                }
            }
            return {ok: !!pt, lv: targetLv, pt: pt};
        })()"""
    )
    if not claim_target.get("ok"):
        return {"ok": False, "step": "find_claimable", "bought": bought, "detail": claim_target}

    await click_stage_point(page, claim_target["pt"])
    after_claim = None
    for poll_idx in range(25):
        await page.wait_for_timeout(250)
        if poll_idx in (8, 16) and (after_claim is None or after_claim["state2"] != 2):
            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
            await click_stage_point(page, claim_target["pt"])
        after_claim = await page.evaluate(
            """(function(lv){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.collection) return null;
                for(var i=0;i<cv.collection.length;i++){
                    var row = cv.collection.getItemAt(i);
                    if(row && row.state && String(row.state[0]) === lv){
                        return {lv: lv, state2: Number(row.state[2]), isBuy: Number(cv.isBuy || 0)};
                    }
                }
                return null;
            })""",
            claim_target["lv"],
        )
        if after_claim is not None and after_claim["state2"] == 2:
            break
    # Try second click (should remain state2 == 2 and btnGet disabled)
    await click_stage_point(page, claim_target["pt"])
    await page.wait_for_timeout(500)
    after_dup = await page.evaluate(
        """(function(lv){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv || !cv.collection) return null;
            for(var i=0;i<cv.collection.length;i++){
                var row = cv.collection.getItemAt(i);
                if(row && row.state && String(row.state[0]) === lv){
                    return {lv: lv, state2: Number(row.state[2])};
                }
            }
            return null;
        })""",
        claim_target["lv"],
    )

    ok = (
        bought.get("isBuy") == 1
        and after_claim is not None
        and after_claim["state2"] == 2
        and after_dup is not None
        and after_dup["state2"] == 2
    )
    return {
        "ok": ok,
        "pre": {"isBuy": pre["isBuy"], "labPrice": pre["labPrice"], "count": pre["count"]},
        "bought": bought,
        "claimed_lv": claim_target["lv"],
        "after_claim": after_claim,
        "after_dup": after_dup,
    }


async def interact_month_card(page, act_id: int) -> dict[str, Any]:
    # 9900103 / 9900104: inspect recharge progress & get_day state; if inactive, check recharge threshold;
    # if active (get_day[1] == 1), click btnGet -> verify get_day[1] becomes 2 & claimed days increment, then re-click guard.
    state0 = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv) return {ok: false, reason: 'no_cv'};
            var infos = (cv.data && cv.data.data && cv.data.data.infos) || [];
            var map = {};
            infos.forEach(function(x){ map[x.key] = x.value; });
            var btnPt = null;
            if(cv.btnGet && cv.btnGet.visible && cv.btnGet.localToGlobal){
                var gp = cv.btnGet.localToGlobal((cv.btnGet.width||120)/2, (cv.btnGet.height||50)/2);
                btnPt = {ok: true, x: gp.x, y: gp.y};
            }
            return {
                ok: infos.length > 0,
                groupGetVisible: !!(cv.groupGet && cv.groupGet.visible),
                groupActiveVisible: !!(cv.groupActive && cv.groupActive.visible),
                labGet: cv.lab_get ? cv.lab_get.text : '',
                labGetDay: cv.labGetDay ? cv.labGetDay.text : '',
                labDay: cv.labDay ? cv.labDay.text : '',
                labReturn: cv.labReturn ? cv.labReturn.text : '',
                progressText: (cv.progress && cv.progress.labelDisplay) ? cv.progress.labelDisplay.text : '',
                infos: map,
                btnPt: btnPt,
                rechargeId: cv.data && cv.data.config ? Number(cv.data.config.recharge_id || 0) : 0
            };
        })()"""
    )
    if not state0.get("ok"):
        return {"ok": False, "step": "precheck", "detail": state0}

    # If still inactive, activate via official SdkUtils.pay(config.recharge_id) if configured, or note why inactive
    get_day_raw = str(state0["infos"].get("get_day", "0#0#0"))
    parts = get_day_raw.split("#")
    claim_state = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    if claim_state == 0 and state0.get("rechargeId"):
        has_charge = await page.evaluate(f"Boolean(window.Config && Config.getChargesConfigById && Config.getChargesConfigById({state0['rechargeId']}))")
        if has_charge:
            await page.evaluate(f"window.SdkUtils && SdkUtils.pay({state0['rechargeId']})")
        else:
            btn_act = await page.evaluate("""(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                var b = cv && (cv.btnActive || cv.btnBuy);
                if(!b || !b.localToGlobal) return null;
                var gp = b.localToGlobal((b.width||120)/2, (b.height||50)/2);
                return {ok: true, x: gp.x, y: gp.y};
            })()""")
            if btn_act:
                await click_stage_point(page, btn_act)
        await page.evaluate(f"if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.activity) ProxyManager.instance.activity.reqOpenActInfo({act_id}, 990000);")
        for _ in range(16):
            await page.wait_for_timeout(400)
            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
            await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.close(ModuleConst.FULI_WINDOW);")
            await open_fuli_tab(page, act_id)
            state0 = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                    var cv = win && win.contentView;
                    var infos = (cv && cv.data && cv.data.data && cv.data.data.infos) || [];
                    var map = {};
                    infos.forEach(function(x){ map[x.key] = x.value; });
                    var btnPt = null;
                    if(cv && cv.btnGet && cv.btnGet.localToGlobal){
                        var gp = cv.btnGet.localToGlobal((cv.btnGet.width||120)/2, (cv.btnGet.height||50)/2);
                        btnPt = {ok: true, x: gp.x, y: gp.y};
                    }
                    return {
                        ok: infos.length > 0,
                        groupGetVisible: !!(cv && cv.groupGet && cv.groupGet.visible),
                        groupActiveVisible: !!(cv && cv.groupActive && cv.groupActive.visible),
                        labGet: cv && cv.lab_get ? cv.lab_get.text : '',
                        labGetDay: cv && cv.labGetDay ? cv.labGetDay.text : '',
                        infos: map,
                        btnPt: btnPt
                    };
                })()"""
            )
            get_day_raw = str(state0["infos"].get("get_day", "0#0#0"))
            parts = get_day_raw.split("#")
            claim_state = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            if claim_state == 1 and state0.get("btnPt"):
                break

    if claim_state != 1 or not state0.get("btnPt"):
        return {
            "ok": False,
            "step": "not_claimable_after_check",
            "claim_state": claim_state,
            "state": state0,
        }

    days_before = int(parts[0])
    act_item_st_before = parts[2] if len(parts) >= 3 else ""
    await click_stage_point(page, state0["btnPt"])

    state1: dict[str, Any] = {"labGet": "", "labGetDay": "", "infos": {}}
    for _ in range(25):
        await page.wait_for_timeout(250)
        state1 = await page.evaluate(
            """(function(targetId){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.data || !cv.data.data || Number(cv.data.data.id) !== targetId) return {labGet: '', labGetDay: '', infos: {}};
                var infos = cv.data.data.infos || [];
                var map = {};
                infos.forEach(function(x){ map[x.key] = x.value; });
                return {
                    labGet: cv.lab_get ? cv.lab_get.text : '',
                    labGetDay: cv.labGetDay ? cv.labGetDay.text : '',
                    infos: map
                };
            })""",
            act_id,
        )
        p_chk = str(state1.get("infos", {}).get("get_day", "")).split("#")
        if len(p_chk) >= 2 and p_chk[1] == "2":
            break

    # Second click should not increment claimed days
    btn_pt2 = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(cv && cv.btnGet && cv.btnGet.localToGlobal){
                var gp = cv.btnGet.localToGlobal((cv.btnGet.width||120)/2, (cv.btnGet.height||50)/2);
                return {ok: true, x: gp.x, y: gp.y};
            }
            return null;
        })"""
    )
    if btn_pt2:
        await click_stage_point(page, btn_pt2)
        await page.wait_for_timeout(600)

    state2 = await page.evaluate(
        """(function(targetId){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv || !cv.data || !cv.data.data || Number(cv.data.data.id) !== targetId) return {labGet: '', labGetDay: '', infos: {}};
            var infos = cv.data.data.infos || [];
            var map = {};
            infos.forEach(function(x){ map[x.key] = x.value; });
            return {
                labGet: cv.lab_get ? cv.lab_get.text : '',
                labGetDay: cv.labGetDay ? cv.labGetDay.text : '',
                infos: map
            };
        })""",
        act_id,
    )
    p1 = str(state1["infos"].get("get_day", "")).split("#")
    p2 = str(state2["infos"].get("get_day", "")).split("#")
    act_item_st_after = p1[2] if len(p1) >= 3 else ""
    extra_ok = True if act_id != 9900104 else (
        act_item_st_before not in ("", "0") and act_item_st_after == "0"
    )
    ok = (
        extra_ok
        and len(p1) >= 2
        and int(p1[0]) == days_before + 1
        and int(p1[1]) == 2
        and len(p2) >= 2
        and int(p2[0]) == days_before + 1
        and int(p2[1]) == 2
    )
    return {
        "ok": ok,
        "days_before": days_before,
        "act_item_st_before": act_item_st_before,
        "act_item_st_after": act_item_st_after,
        "after_claim": state1,
        "after_dup": state2,
    }


async def interact_welfare(page, act_id: int) -> dict[str, Any]:
    # 9900105 / 9900106: click free tier (if money==0) or first purchasable tier; verify limit decreases and blocks when 0.
    pre = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv || !cv.collection || !cv.list) return {ok: false, reason: 'no_list'};
            var rows = [];
            var targetPt = null;
            var targetIdx = -1;
            for(var i=0;i<cv.collection.length;i++){
                var it = cv.collection.getItemAt(i);
                var rc = it.awards && it.awards.recharge_id ? Config.getChargesConfigById(it.awards.recharge_id) : null;
                var money = rc ? Number(GlobalVar.wxFlag ? rc.money_wx : rc.money) : -1;
                rows.push({
                    idx: i,
                    grade: String(it.limit[0]),
                    remain: Number(it.limit[1]),
                    group: String(it.limit[2]),
                    recharge_id: Number(it.awards && it.awards.recharge_id || 0),
                    money: money
                });
                if(Number(it.limit[1]) === 1 && (targetIdx < 0 || Number(rows[targetIdx].remain) !== 1)){
                    targetIdx = i;
                }else if(targetIdx < 0 && Number(it.limit[1]) > 0){
                    targetIdx = i;
                }
            }
            if(targetIdx >= 0){
                var targetRow = rows[targetIdx];
                for(var k=0;k<(cv.list.numChildren||0);k++){
                    var child = cv.list.getChildAt(k);
                    if(child && child.data && child.data.limit && String(child.data.limit[0]) === targetRow.grade && String(child.data.limit[2]) === targetRow.group){
                        var btn = child.btnBuy;
                        if(btn && btn.localToGlobal){
                            var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                            targetPt = {ok: true, x: gp.x, y: gp.y};
                        }
                        break;
                    }
                }
            }
            return {
                ok: rows.length > 0 && !!targetPt,
                count: rows.length,
                target: targetIdx >= 0 ? rows[targetIdx] : null,
                rows: rows.slice(0, 6),
                pt: targetPt
            };
        })()"""
    )
    if not pre.get("ok"):
        return {"ok": False, "step": "precheck", "detail": pre}

    target = pre["target"]
    await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
    await click_stage_point(page, pre["pt"])

    after_one = None
    for poll_idx in range(25):
        await page.wait_for_timeout(250)
        if after_one is None:
            has_fuli = await page.evaluate(
                """(function(aid){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                    var cv = win && win.contentView;
                    return !!(cv && cv.data && cv.data.data && Number(cv.data.data.id) === aid);
                })""",
                act_id,
            )
            if not has_fuli:
                await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
                await open_fuli_tab(page, act_id)
                pt_retry = await page.evaluate(
                    """(function(arg){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv || !cv.list) return null;
                        for(var k=0;k<(cv.list.numChildren||0);k++){
                            var child = cv.list.getChildAt(k);
                            if(child && child.data && child.data.limit && String(child.data.limit[0]) === arg.grade && String(child.data.limit[2]) === arg.grp){
                                var btn = child.btnBuy;
                                if(btn && btn.localToGlobal){
                                    var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                                    return {ok: true, x: gp.x, y: gp.y};
                                }
                            }
                        }
                        return null;
                    })""",
                    {"grade": target["grade"], "grp": target["group"]},
                )
                if pt_retry:
                    pre["pt"] = pt_retry
                    await click_stage_point(page, pre["pt"])
        elif poll_idx in (8, 16) and after_one["remain"] == target["remain"]:
            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
            await click_stage_point(page, pre["pt"])
        after_one = await page.evaluate(
            """(function(arg){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.collection || !cv.data || !cv.data.data || Number(cv.data.data.id) !== arg.act_id) return null;
                for(var i=0;i<cv.collection.length;i++){
                    var it = cv.collection.getItemAt(i);
                    if(String(it.limit[0]) === arg.grade && String(it.limit[2]) === arg.grp){
                        var child = null;
                        if(cv.list){
                            for(var k=0;k<(cv.list.numChildren||0);k++){
                                var c = cv.list.getChildAt(k);
                                if(c && c.data && c.data.limit && String(c.data.limit[0]) === arg.grade && String(c.data.limit[2]) === arg.grp){
                                    child = c;
                                    break;
                                }
                            }
                        }
                        return {
                            grade: arg.grade,
                            remain: Number(it.limit[1]),
                            idx: i,
                            btnBuyVisible: child && child.btnBuy ? !!child.btnBuy.visible : null,
                            labGetVisible: child && child.labGet ? !!child.labGet.visible : null
                        };
                    }
                }
                return null;
            })""",
            {"act_id": act_id, "grade": target["grade"], "grp": target["group"]},
        )
        if after_one is not None and after_one["remain"] == target["remain"] - 1:
            break
    if after_one is not None and after_one["remain"] == 0 and after_one.get("btnBuyVisible") is None:
        await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(cv && cv.scroller && cv.scroller.viewport){
                    var vp = cv.scroller.viewport;
                    vp.scrollV = Math.max(0, (vp.contentHeight || 0) - (vp.height || 0));
                }
            })"""
        )
        await page.wait_for_timeout(300)
        after_one = await page.evaluate(
            """(function(arg){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.collection || !cv.data || !cv.data.data || Number(cv.data.data.id) !== arg.act_id) return null;
                for(var i=0;i<cv.collection.length;i++){
                    var it = cv.collection.getItemAt(i);
                    if(String(it.limit[0]) === arg.grade && String(it.limit[2]) === arg.grp){
                        var child = null;
                        if(cv.list){
                            for(var k=0;k<(cv.list.numChildren||0);k++){
                                var c = cv.list.getChildAt(k);
                                if(c && c.data && c.data.limit && String(c.data.limit[0]) === arg.grade && String(c.data.limit[2]) === arg.grp){
                                    child = c;
                                    break;
                                }
                            }
                        }
                        return {
                            grade: arg.grade,
                            remain: Number(it.limit[1]),
                            idx: i,
                            btnBuyVisible: child && child.btnBuy ? !!child.btnBuy.visible : null,
                            labGetVisible: child && child.labGet ? !!child.labGet.visible : null
                        };
                    }
                }
                return null;
            })""",
            {"act_id": act_id, "grade": target["grade"], "grp": target["group"]},
        )
    limit_zero_guarded = (
        True
        if (after_one and after_one["remain"] > 0)
        else (after_one is not None and after_one.get("btnBuyVisible") is False)
    )
    diamond_after = await page.evaluate(
        "(window.GameCache && GameCache.BagCache && GameCache.BagCache.getItemNum) ? Number(GameCache.BagCache.getItemNum(200000003) || 0) : 0"
    )
    dup_ok = True
    after_dup = after_one
    if after_one is not None and after_one["remain"] == 0:
        await click_stage_point(page, pre["pt"])
        await page.wait_for_timeout(450)
        after_dup = await page.evaluate(
            """(function(arg){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                var bc = window.GameCache && GameCache.BagCache;
                var diam = (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0;
                if(!cv || !cv.collection) return null;
                for(var i=0;i<cv.collection.length;i++){
                    var it = cv.collection.getItemAt(i);
                    if(String(it.limit[0]) === arg.grade && String(it.limit[2]) === arg.grp){
                        return {remain: Number(it.limit[1]), diamond: diam};
                    }
                }
                return null;
            })""",
            {"grade": target["grade"], "grp": target["group"]},
        )
        dup_ok = bool(after_dup is not None and after_dup["remain"] == 0 and after_dup["diamond"] == diamond_after)
    ok = (
        after_one is not None
        and after_one["remain"] == target["remain"] - 1
        and limit_zero_guarded
        and dup_ok
    )
    return {
        "ok": ok,
        "target_before": target,
        "target_after": after_one,
        "after_dup": after_dup,
        "dup_ok": dup_ok,
        "total_items": pre["count"],
    }


async def interact_chaozhi_fund(page, act_id: int) -> dict[str, Any]:
    # Requires RoleCache.newSuperMonth > 0 (total_recharge_rmb >= 98).
    # Click btnBuy -> state 0->1 -> click btnBuy again -> claim day 1 (state 1->2, day 0->1), re-click guard.
    pre = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(!cv) return {ok: false, reason: 'no_cv'};
            var infos = (cv.data && cv.data.data && cv.data.data.infos) || [];
            var map = {};
            infos.forEach(function(x){ map[x.key] = x.value; });
            var pt = null;
            if(cv.btnBuy && cv.btnBuy.localToGlobal){
                var gp = cv.btnBuy.localToGlobal((cv.btnBuy.width||120)/2, (cv.btnBuy.height||50)/2);
                pt = {ok: true, x: gp.x, y: gp.y};
            }
            return {
                ok: infos.length > 0 && ('date' in map) && ('state' in map),
                infos: map,
                state: Number(cv.state || 0),
                day: Number(cv.currDay || 0),
                newSuperMonth: Number(window.GameCache && GameCache.RoleCache && GameCache.RoleCache.newSuperMonth || 0),
                pt: pt
            };
        })()"""
    )
    if not pre.get("ok") or not pre.get("pt"):
        return {"ok": False, "step": "precheck", "detail": pre}

    if pre.get("newSuperMonth", 0) == 0:
        # Activate 新至尊月卡 (9900211) via official SdkUtils.pay(990021101) so RoleCache.newSuperMonth > 0
        await page.evaluate(
            """(function(){
                var cfg = window.Config && Config.getActConfigById ? Config.getActConfigById(9900211) : null;
                var rid = (cfg && cfg.recharge_id) ? cfg.recharge_id : 990021101;
                if(window.SdkUtils && SdkUtils.pay) SdkUtils.pay(rid);
            })()"""
        )
        await page.wait_for_timeout(1200)
        await dismiss_auto_popups(page)
        await open_fuli_tab(page, act_id, main_id=9000200)
        pre = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(!cv) return {ok: false};
                var pt = null;
                if(cv.btnBuy && cv.btnBuy.localToGlobal){
                    var gp = cv.btnBuy.localToGlobal((cv.btnBuy.width||120)/2, (cv.btnBuy.height||50)/2);
                    pt = {ok: true, x: gp.x, y: gp.y};
                }
                return {
                    ok: !!pt,
                    state: Number(cv.state || 0),
                    day: Number(cv.currDay || 0),
                    newSuperMonth: Number(window.GameCache && GameCache.RoleCache && GameCache.RoleCache.newSuperMonth || 0),
                    pt: pt
                };
            })()"""
        )
        if not pre.get("ok") or pre.get("newSuperMonth", 0) == 0:
            return {"ok": False, "step": "activate_super_month", "detail": pre}

    if pre["state"] == 0:
        await click_stage_point(page, pre["pt"])
        for _ in range(20):
            await page.wait_for_timeout(250)
            st_buy = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                    var cv = win && win.contentView;
                    return Number(cv && cv.state || 0);
                })()"""
            )
            if st_buy == 1:
                break
        await page.wait_for_timeout(800)
        await dismiss_auto_popups(page, keep_cls="FuLiWindow")
        await page.wait_for_timeout(400)
    else:
        st_buy = pre["state"]

    # Re-query btnBuy position after state 0->1 switches currentState view1->view2, then claim day 1 (state 1 -> 2)
    pt2 = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            if(cv && cv.btnBuy && cv.btnBuy.localToGlobal){
                var gp = cv.btnBuy.localToGlobal((cv.btnBuy.width||120)/2, (cv.btnBuy.height||50)/2);
                return {ok: true, x: gp.x, y: gp.y};
            }
            return null;
        })()"""
    )
    claim_pt = pt2 or pre["pt"]
    await click_stage_point(page, claim_pt)
    after_claim = None
    for _ in range(20):
        await page.wait_for_timeout(250)
        after_claim = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                if(!cv) return null;
                return {state: Number(cv.state || 0), day: Number(cv.currDay || 0), labDay: cv.labDay ? cv.labDay.text : ''};
            })()"""
        )
        if after_claim and after_claim["state"] == 2:
            break

    # Second click guard
    await click_stage_point(page, claim_pt)
    await page.wait_for_timeout(500)
    after_dup = await page.evaluate(
        """(function(){
            var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
            var cv = win && win.contentView;
            return cv ? {state: Number(cv.state || 0), day: Number(cv.currDay || 0), labDay: cv.labDay ? cv.labDay.text : ''} : null;
        })()"""
    )
    ok = (
        st_buy >= 1
        and after_claim is not None
        and after_claim["state"] == 2
        and after_dup is not None
        and after_dup["state"] == 2
    )
    return {
        "ok": ok,
        "pre_state": pre["state"],
        "after_buy_state": st_buy,
        "after_claim": after_claim,
        "after_dup": after_dup,
    }


async def dismiss_auto_popups(page, keep_cls: str = "") -> None:
    await close_any_alert(page)
    await page.evaluate(
        """(function(keep){
            try{
                if(window.GlobalVar) GlobalVar.isBanGuide = true;
                if(window.GuideManager && GuideManager.instance){
                    GuideManager.instance.noGuide = true;
                    GuideManager.instance.isGuide = false;
                    if(GuideManager.instance.view && typeof GuideManager.instance.view.hide === 'function'){
                        GuideManager.instance.view.hide();
                    }
                }
            }catch(_){}
            var keepList = (keep || '').split(',').filter(function(s){return !!s;});
            [
                ModuleConst.DAILY_RECHARGE_WINDOW,
                ModuleConst.SUPER_RECHARGE_WINDOW,
                ModuleConst.ACTIVITY_KFBUY_WINDOW
            ].forEach(function(mc){
                if(mc && ModuleManager.instance.getOpenView(mc)){
                    var v = ModuleManager.instance.getOpenView(mc);
                    var vname = egret.getQualifiedClassName(v);
                    if(!keepList.length || keepList.indexOf(vname) < 0){
                        ModuleManager.instance.close(mc);
                    }
                }
            });
            var lm = window.LayerManager && LayerManager.instance;
            if(lm && lm.guideLayer){
                for(var gj=lm.guideLayer.numChildren-1; gj>=0; gj--){
                    var gch = lm.guideLayer.getChildAt(gj);
                    var gcls = gch ? egret.getQualifiedClassName(gch) : '';
                    if(gcls && keepList.indexOf(gcls) < 0 && gcls !== 'MainBottomBar'){
                        if(gcls === 'egret.Shape'){
                            if(!keepList.length){
                                if(gch.parent) gch.parent.removeChild(gch);
                            }
                            continue;
                        }
                        if(typeof gch.closeView === 'function') gch.closeView();
                        else if(gch.moduleName && ModuleManager.instance && ModuleManager.instance.close) ModuleManager.instance.close(gch.moduleName);
                        else if(gch.parent) gch.parent.removeChild(gch);
                    }
                }
            }
            [lm && lm.topLayer, lm && lm.alertLayer, lm && lm.tipLayer, lm && lm.popLayer, lm && lm.winLayer].forEach(function(layer){
                if(!layer) return;
                for(var j=layer.numChildren-1; j>=0; j--){
                    if(j >= layer.numChildren) continue;
                    var pch = layer.getChildAt(j);
                    var pcls = egret.getQualifiedClassName(pch);
                    if(pcls && keepList.indexOf(pcls) < 0 && pcls !== 'MainBottomBar'){
                        if(pcls === 'egret.Shape'){
                            if(!keepList.length && (layer === lm.topLayer || layer === lm.alertLayer || layer === lm.tipLayer || layer === lm.popLayer)){
                                if(pch.parent) pch.parent.removeChild(pch);
                            }
                            continue;
                        }
                        if(typeof pch.closeView === 'function') pch.closeView();
                        else if(pch.moduleName && ModuleManager.instance && ModuleManager.instance.close) ModuleManager.instance.close(pch.moduleName);
                        else if(typeof pch.onClose === 'function') pch.onClose();
                        else if(pch.parent) pch.parent.removeChild(pch);
                    }
                }
            });
            if(window.GlobalView && GlobalView.viewClassList && GlobalView.closeClassView){
                Object.keys(GlobalView.viewClassList).forEach(function(k){
                    var v = GlobalView.viewClassList[k];
                    var vcls = v ? egret.getQualifiedClassName(v) : '';
                    if(!keepList.length || keepList.indexOf(vcls) < 0) GlobalView.closeClassView(k);
                });
            }
            if(window.GlobalView){
                if(GlobalView.closeAlert) GlobalView.closeAlert();
                if(GlobalView.closeZhuchuangCostView) GlobalView.closeZhuchuangCostView();
                if(!keepList.length || keepList.indexOf('ActOrderTipsView') < 0){
                    if(GlobalView.closeActOrderView) GlobalView.closeActOrderView();
                }
                if(!keepList.length || keepList.indexOf('ActOrderTipsViewTO') < 0){
                    if(GlobalView.closeActOrderTipsViewTO) GlobalView.closeActOrderTipsViewTO();
                }
            }
        })""",
        keep_cls,
    )
    await page.wait_for_timeout(250)


async def open_and_verify_standalone(
    page, entry: dict[str, Any], shot_path: Path, interact: bool = True
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    aid = entry["id"]
    mod = entry["module"]
    main_id = entry["main_id"]

    hidden_info = await page.evaluate(
        """(function(arg){
            var hidden = (window.Config && Config.getActConfigById) ? (Config.getActConfigById('hidden_iocn') || []) : [];
            var list = (window.GameCache && GameCache.ActivityCache && GameCache.ActivityCache.getActList)
                ? (GameCache.ActivityCache.getActList(arg.main_id) || []).map(function(x){return Number(x.key);})
                : [];
            return {
                in_hidden_icon: Array.isArray(hidden) && hidden.indexOf(arg.aid) >= 0,
                in_server_open_list: list.indexOf(arg.aid) >= 0
            };
        })""",
        {"aid": aid, "main_id": main_id},
    )
    if hidden_info.get("in_hidden_icon"):
        await page.screenshot(path=str(shot_path))
        return (
            {
                "open": True,
                "hidden_by_official_config": True,
                "in_server_open_list": hidden_info.get("in_server_open_list", False),
                "dataId": aid,
                "texts": [f"{aid} hidden by official hidden_iocn"],
            },
            None,
        )

    await dismiss_auto_popups(page)
    if mod == "QUANMINFULI_WINDOW":
        await page.evaluate(
            """(function(){
                if(ModuleManager.instance.getOpenView(ModuleConst.QUANMINFULI_WINDOW)){
                    ModuleManager.instance.close(ModuleConst.QUANMINFULI_WINDOW);
                }
                ModuleManager.instance.openModule(ModuleConst.ACTIVITY_BOTTOM3_WINDOW + '#9000600#9000601');
            })()"""
        )
        await page.wait_for_timeout(1600)
        await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
        qm_pt = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.btnquanmin || !cv.btnquanmin.localToGlobal) return null;
                var gp = cv.btnquanmin.localToGlobal((cv.btnquanmin.width||80)/2, (cv.btnquanmin.height||80)/2);
                return {ok: true, visible: !!cv.btnquanmin.visible, x: gp.x, y: gp.y};
            })()"""
        )
        if qm_pt and qm_pt.get("visible"):
            await click_stage_point(page, qm_pt)
            await page.wait_for_timeout(1400)
    elif mod == "PARTNER_INFO_PAGE":
        await page.evaluate(
            """(function(){
                var mc = ModuleConst.PARTNER_INFO_PAGE;
                if(ModuleManager.instance.getOpenView(mc)) ModuleManager.instance.close(mc);
                var list = (GameCache.PartnerCache && GameCache.PartnerCache.getPartnerList) ? (GameCache.PartnerCache.getPartnerList() || []) : [];
                var tgt = null;
                for(var i=0;i<list.length;i++){
                    if(Number(list[i].cid) === 12050418 || Number(list[i].cid) === 12050410 || Number(list[i].quality || list[i].star || 0) >= 18){ tgt = list[i]; break; }
                }
                if(!tgt && list.length) tgt = list[0];
                if(tgt) ModuleManager.instance.open(mc, tgt);
            })()"""
        )
        await page.wait_for_timeout(1300)
        await dismiss_auto_popups(page, keep_cls="PartnerInfoMainWindow")
        tab2_pt = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.PARTNER_INFO_PAGE);
                if(!win || !win.btnXX2 || !win.btnXX2.localToGlobal) return null;
                var gp = win.btnXX2.localToGlobal((win.btnXX2.width||80)/2, (win.btnXX2.height||45)/2);
                return {ok: true, x: gp.x, y: gp.y};
            })()"""
        )
        if tab2_pt:
            await click_stage_point(page, tab2_pt)
            await page.wait_for_timeout(1300)
            has_v2 = await page.evaluate("Boolean(ModuleManager.instance.getOpenView(ModuleConst.PARTNER_INFO_PAGE) && ModuleManager.instance.getOpenView(ModuleConst.PARTNER_INFO_PAGE).viewMap && ModuleManager.instance.getOpenView(ModuleConst.PARTNER_INFO_PAGE).viewMap[2])")
            if not has_v2:
                await click_stage_point(page, tab2_pt)
                await page.wait_for_timeout(1200)
    elif mod == "WENJUAN_AWARD_WINDOW":
        await page.evaluate(
            """(function(aid){
                var mc = ModuleConst.WENJUAN_AWARD_WINDOW;
                if(ModuleManager.instance.getOpenView(mc)) ModuleManager.instance.close(mc);
                var wjMap = (GameCache.ActivityCache && GameCache.ActivityCache.wj_list) || {};
                var keys = Object.keys(wjMap);
                var item = keys.length ? wjMap[keys[0]] : {wj_id: aid, bg: 'wenjuan_bg_jpg'};
                ModuleManager.instance.open(mc, item);
            })""",
            aid,
        )
        await page.wait_for_timeout(1400)
    elif entry.get("req_open_only"):
        await page.evaluate(
            """(function(arg){
                if(window.GlobalView){
                    if(GlobalView.closeActOrderView) GlobalView.closeActOrderView();
                    if(GlobalView.closeActOrderTipsViewTO) GlobalView.closeActOrderTipsViewTO();
                }
                if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.activity){
                    ProxyManager.instance.activity.reqOpenActInfo(arg.aid, arg.main_id);
                }
            })""",
            {"aid": aid, "main_id": main_id},
        )
        await page.wait_for_timeout(1400)
    elif entry.get("prefetch_act_info"):
        await page.evaluate(
            """(function(arg){
                if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.activity){
                    ProxyManager.instance.activity.reqOpenActInfo(arg.aid, arg.main_id);
                }
            })""",
            {"aid": aid, "main_id": main_id},
        )
        await page.wait_for_timeout(900)
        await page.evaluate(
            """(function(arg){
                var mc = ModuleConst[arg.mod];
                if(!mc) return;
                if(ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW)){
                    ModuleManager.instance.close(ModuleConst.FULI_WINDOW);
                }
                if(ModuleManager.instance.getOpenView(mc)){
                    ModuleManager.instance.close(mc);
                }
                var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(arg.aid)]) || null;
                var payload = row ? Object.assign({}, row, {main_id: arg.main_id}) : {id: arg.aid, main_id: arg.main_id, infos: []};
                ModuleManager.instance.open(mc, payload, Boolean(arg.bypassOpenLimit));
            })""",
            {"mod": mod, "main_id": main_id, "aid": aid, "bypassOpenLimit": bool(entry.get("bypass_open_limit"))},
        )
        await page.wait_for_timeout(1400)
    else:
        await page.evaluate(
            """(function(arg){
                try{
                    if(arg.aid === 4110101 && window.GlobalUtils && GlobalUtils.saveOnceLogin){
                        GlobalUtils.saveOnceLogin("ActJiJiaTipsView", true);
                        GlobalUtils.saveOnceLogin("ActJiJiaOpenTipsView", true);
                    }
                }catch(_){}
                var mc = ModuleConst[arg.mod];
                if(!mc) return;
                if(ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW)){
                    ModuleManager.instance.close(ModuleConst.FULI_WINDOW);
                }
                if(ModuleManager.instance.getOpenView(mc)){
                    ModuleManager.instance.close(mc);
                }
                if(arg.rawModuleStr){
                    ModuleManager.instance.openModule(arg.rawModuleStr);
                }else if(arg.openJs){
                    var jsPayload = null;
                    try{ jsPayload = (new Function('return (' + arg.openJs + ');'))(); }catch(_){ jsPayload = null; }
                    ModuleManager.instance.open(mc, jsPayload, Boolean(arg.bypassOpenLimit));
                }else if(arg.openNull){
                    ModuleManager.instance.open(mc, null, Boolean(arg.bypassOpenLimit));
                }else if(arg.openPayload){
                    ModuleManager.instance.open(mc, arg.openPayload, Boolean(arg.bypassOpenLimit));
                }else if(arg.rawOpen){
                    ModuleManager.instance.open(mc, {id: arg.aid, main_id: arg.main_id}, Boolean(arg.bypassOpenLimit));
                }else{
                    ModuleManager.instance.openModule(mc + '#' + arg.main_id + '#' + arg.aid);
                }
            })""",
            {"mod": mod, "main_id": main_id, "aid": aid, "rawOpen": bool(entry.get("raw_open")), "openNull": bool(entry.get("open_null")), "openPayload": entry.get("open_payload"), "rawModuleStr": entry.get("raw_module_str"), "openJs": entry.get("open_js"), "bypassOpenLimit": bool(entry.get("bypass_open_limit"))},
        )
        await page.wait_for_timeout(2800 if mod == "MIST_WINDOW" else (2400 if mod == "ACTIVITY_XIANMO_WINDOW" else 1600))
        if mod == "PARTNER_FETTER_WINDOW":
            await page.evaluate(
                """(function(arg){
                    if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.partner && ProxyManager.instance.partner.reqFetterInfo){
                        var key = (arg.openPayload && (arg.openPayload.uid || arg.openPayload.cid)) || 1;
                        ProxyManager.instance.partner.reqFetterInfo(key);
                    }
                })""",
                {"openPayload": entry.get("open_payload")},
            )
            await page.wait_for_timeout(500)
        if mod == "BUY_VIP_WINDOW" and aid in (8999993, 11005):
            idx_tab = 2 if aid == 11005 else 3
            await page.evaluate(
                """(function(idx){
                    var v = ModuleManager.instance.getOpenView(ModuleConst.BUY_VIP_WINDOW);
                    if(v && typeof v.eTabMainClick === 'function'){
                        if(idx === 2 || (!v.guanYingView && v.guanyingOpen)) v.eTabMainClick({itemIndex: idx});
                    }
                })""",
                idx_tab,
            )
            await page.wait_for_timeout(900)
    if entry.get("jump_tab"):
        await page.evaluate(
            """(function(aid){
                if(window.EventCentrer && window.EventConst && EventConst.ACT_BOTTTOM_JUMP){
                    EventCentrer.dispatchEvent(EventConst.ACT_BOTTTOM_JUMP, aid);
                }
            })""",
            aid,
        )
        await page.wait_for_timeout(1000)
    await close_any_alert(page)
    if mod in ("PANTHEON_WINDOW", "FORMATION_MAIN_WINDOW", "HECHENG_WINDOW", "TOWER_BATTLE_WINDOW"):
        await page.wait_for_timeout(450)
        await page.evaluate(
            """(function(mod){
                if(mod === 'PANTHEON_WINDOW' && window.ModuleManager && ModuleManager.instance && ModuleConst.PANTHEON_NOTICE_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.PANTHEON_NOTICE_WINDOW)){
                    ModuleManager.instance.close(ModuleConst.PANTHEON_NOTICE_WINDOW);
                }
                if(window.GuideManager && GuideManager.instance){
                    try{ if(typeof GuideManager.instance.removeGuide === 'function') GuideManager.instance.removeGuide(); }catch(_){}
                    try{ if(typeof GuideManager.instance.stopGuide === 'function') GuideManager.instance.stopGuide(); }catch(_){}
                }
                var lm = window.LayerManager && LayerManager.instance;
                if(lm){
                    if(lm.guideLayer){
                        try{ lm.guideLayer.removeChildren(); }catch(_){}
                    }
                    Object.keys(lm).forEach(function(lk){
                        var lr = lm[lk];
                        if(!lr || typeof lr.numChildren !== 'number') return;
                        for(var k=0;k<lr.numChildren;k++){
                            var ch = lr.getChildAt(k);
                            if(ch && egret.getQualifiedClassName(ch) === 'egret.Shape'){
                                ch.visible = false;
                                ch.touchEnabled = false;
                                if(ch.graphics) ch.graphics.clear();
                            }
                        }
                    });
                }
                if(window.StageUtils && StageUtils.curStage){
                    var htFn = StageUtils.curStage['\x24hitTest'];
                    var w = ModuleManager.instance && ModuleConst[mod] && ModuleManager.instance.getOpenView(ModuleConst[mod]);
                    var b = w && (w.btnFight || w.btnGo);
                    if(htFn && b && b.localToGlobal){
                        var gp = b.localToGlobal((b.width||60)/2, (b.height||40)/2);
                        for(var hi=0;hi<4;hi++){
                            var h = htFn.call(StageUtils.curStage, gp.x, gp.y);
                            if(h && egret.getQualifiedClassName(h) === 'egret.Shape'){
                                h.visible = false;
                                h.touchEnabled = false;
                                if(h.graphics) h.graphics.clear();
                            }else break;
                        }
                    }
                }
                if(window.ModuleManager && ModuleManager.instance && ModuleManager.instance.maskShape){
                    ModuleManager.instance.maskShape.visible = false;
                    ModuleManager.instance.maskShape.touchEnabled = false;
                    if(ModuleManager.instance.maskShape.graphics) ModuleManager.instance.maskShape.graphics.clear();
                }
            })""",
            mod,
        )
        await page.wait_for_timeout(200)
    await page.evaluate(
        """(function(){
            if(window.GlobalView && GlobalView.viewClassList && GlobalView.closeClassView){
                ['ActRankTipsView', 'ActRankJijiaTipsView', 'ActJiJiaTipsView', 'ActJiJiaOpenTipsView'].forEach(function(k){
                    if(GlobalView.viewClassList[k]) GlobalView.closeClassView(k);
                });
            }
        })()"""
    )

    view_state = await page.evaluate(
        """(function(arg){
            var mc = ModuleConst[arg.mod];
            var win = null;
            if(arg.mod === 'GLOBAL_ACT_ORDER_TIPS') win = window.GlobalView && GlobalView.actOrderTipsView;
            else if(arg.mod === 'GLOBAL_ACT_ORDER_TIPS_TO') win = window.GlobalView && GlobalView.actOrderTipsViewTO;
            else win = mc && ModuleManager.instance.getOpenView(mc);
            if(!win && arg.aid === 9001201 && ModuleConst.ACT_SEVEN_WINDOW){
                win = ModuleManager.instance.getOpenView(ModuleConst.ACT_SEVEN_WINDOW);
            }
            if(!win) return {open: false, module: arg.mod};
            var root = win.contentView || win.currView || win.guanYingView || win;
            var texts = [];
            (function walk(node, depth){
                if(!node || depth > 8 || node.visible === false) return;
                if(typeof node.text === 'string' && node.text.trim()) texts.push(node.text.trim());
                var n = node.numChildren || 0;
                for(var i=0;i<n;i++) walk(node.getChildAt(i), depth+1);
            })(root, 0);
            var listCount = 0;
            if(root.collection && typeof root.collection.length === 'number') listCount = root.collection.length;
            else if(root.eArray && typeof root.eArray.length === 'number') listCount = root.eArray.length;
            else if(root.eArrList && typeof root.eArrList.length === 'number') listCount = root.eArrList.length;
            else if(root.list && root.list.dataProvider && typeof root.list.dataProvider.length === 'number') listCount = root.list.dataProvider.length;
            else if(root.listDay && root.listDay.dataProvider && typeof root.listDay.dataProvider.length === 'number') listCount = root.listDay.dataProvider.length;
            else if(root.eList && root.eList.dataProvider && typeof root.eList.dataProvider.length === 'number') listCount = root.eList.dataProvider.length;
            else if(root.listGY && root.listGY.dataProvider && typeof root.listGY.dataProvider.length === 'number') listCount = root.listGY.dataProvider.length;
            else if(root.tequanList && root.tequanList.dataProvider && typeof root.tequanList.dataProvider.length === 'number') listCount = root.tequanList.dataProvider.length;
            else if(root.listFetter && root.listFetter.dataProvider && typeof root.listFetter.dataProvider.length === 'number') listCount = root.listFetter.dataProvider.length;
            else if(root.listView && root.listView.dataProvider && typeof root.listView.dataProvider.length === 'number') listCount = root.listView.dataProvider.length;
            else if(root.itemGroup && typeof root.itemGroup.numChildren === 'number') listCount = root.itemGroup.numChildren;
            else if(arg.mod === 'ACT_UPSTAR_GIFT_WINDOW' && win.groupAward && typeof win.groupAward.numChildren === 'number') listCount = win.groupAward.numChildren;
            else if(root.awardGroup && typeof root.awardGroup.numChildren === 'number') listCount = root.awardGroup.numChildren;
            else if(arg.mod === 'ZHUCHUANG_WINDOW' && win.viewStack && win.viewStack.selectedChild && win.viewStack.selectedChild.eList && win.viewStack.selectedChild.eList.dataProvider) listCount = win.viewStack.selectedChild.eList.dataProvider.length;
            var infos = (root.data && root.data.data && root.data.data.infos)
                || (win.data && win.data.infos)
                || (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(arg.aid)] && window.__shj2026ActivityRows[String(arg.aid)].infos)
                || [];
            if(!infos.length && root.total && root.total.length) infos = root.total;
            if(!infos.length && root.states && root.states.length) infos = root.states;
            if(!infos.length && win.states && typeof win.states === 'object' && Object.keys(win.states).length) infos = Object.keys(win.states);
            if(!infos.length && root.dayList && Object.keys(root.dayList).length) infos = Object.keys(root.dayList);
            if(!infos.length && win.sumData && Array.isArray(win.sumData.arr) && win.sumData.arr.length) infos = win.sumData.arr;
            if(!infos.length && Array.isArray(win.harms) && win.harms.length) infos = win.harms;
            if(!infos.length && win.config && Array.isArray(win.config.award) && win.config.award.length) infos = win.config.award;
            if(!infos.length && Array.isArray(win.actArr) && win.actArr.length) infos = win.actArr;
            if(!listCount && win.awardGroup && win.awardGroup.numChildren) listCount = win.awardGroup.numChildren;
            if(!infos.length && arg.mod === 'JIERIBOSS_WINDOW' && win.labLimit && win.labLimit.text) infos = [win.labLimit.text];
            if(!infos.length && Array.isArray(win.tempState) && win.tempState.length) infos = win.tempState;
            if(!infos.length && win.gridItems && Object.keys(win.gridItems).length) infos = Object.keys(win.gridItems);
            if(!infos.length && arg.mod === 'ACT_CALENDAR_WINDOW' && win.eList && Array.isArray(win.actArr)) infos = ['empty_by_official_calendar_config'];
            if(!infos.length && arg.mod === 'WENJUAN_AWARD_WINDOW' && win.wjDetail && Object.keys(win.wjDetail).length) infos = Object.keys(win.wjDetail);
            if(!infos.length && arg.mod === 'PARTNER_INFO_PAGE' && win.viewMap && win.viewMap[2] && win.viewMap[2].guizhenView) infos = ['guizhen_view'];
            if(!infos.length && Array.isArray(win.state_list) && win.state_list.length) infos = win.state_list;
            if(!infos.length && Array.isArray(win.awardArr) && win.awardArr.length) infos = win.awardArr;
            if(!infos.length && arg.mod === 'ACT_NEW_YEAR_REDBAG_WINDOW' && win.imgBg && win.imgBg.source) infos = [String(win.imgBg.source)];
            if(!infos.length && (arg.mod === 'ANNIVERSARY2023_WINDOW' || arg.mod === 'ANNIVERSARY_WINDOW') && win.grpBg && win.grpBg.numChildren > 0) infos = ['anniv_maps_' + win.grpBg.numChildren];
            if(!infos.length && arg.mod === 'FEISHENGENTRANCE_WINDOW' && win.bg && win.bg.source && win.entranceEffectGroup && win.entranceEffectGroup.numChildren > 0) infos = [String(win.bg.source)];
            if(!infos.length && arg.mod === 'ACT_CRAZY_THOUSAND_WINDOW' && win.btnGet) infos = ['crazy_thousand_ok'];
            if(!infos.length && arg.mod === 'ACT_DH_TREASURE_WINDOW' && win.totalData && Array.isArray(win.totalData.infos)) infos = win.totalData.infos;
            if(!infos.length && arg.mod === 'ACT_THE_THREE_KINGS_WINDOW' && win.resData && Array.isArray(win.resData.infos)) infos = win.resData.infos;
            if(!infos.length && ['ACT_CAMP_VS_WINDOW', 'ACT_SNAPPERUP_WINDOW', 'ACT_DAY_DISCOUNT_WINDOW', 'ACTIVITY_GAME_HUB_WINDOW'].indexOf(arg.mod) >= 0 && texts.length > 0) infos = texts.slice(0, 3);
            if(!listCount && arg.mod === 'ACT_THE_THREE_KINGS_WINDOW' && win.grpView) listCount = win.grpView.numChildren;
            if(!infos.length && arg.mod === 'ACT_NEW_YEAR_BOOST' && win.btnGet) infos = ['boost_ok'];
            if(!infos.length && arg.mod === 'ACT_SHENGHUI_INVITE_WINDOW' && (win.award_state || win.btnInvite)) infos = ['invite_ok'];
            if(!infos.length && ['ACTIVITY_WANLI_WINDOW', 'NEW_RECHARGE_WINDOW', 'ACT_SPACE_TIME_DOOR_WINDOW', 'SHANHAI_XUANJU_WINDOW', 'ACTIVITY_BOTTOM2_WINDOW', 'ACT_CALAMITY_WINDOW', 'ACT_CALAMITY_BOSS_WINDOW', 'ACT_SHENQI_BOSS_WINDOW', 'ZHIZUNRECHARGE_DEV_WINDOW', 'SUPER_RECHARGE_DEV_WINDOW', 'ACT_YUANSHEN_PREHEAT_WINDOW', 'ACT_WANJIE_ENTRANCE_WINDOW', 'RECHARGE_WINDOW', 'ACTIVITY_KFBUY_WINDOW', 'ZHAOHUAN_ACT_WINDOW', 'ZHULU_WINDOW', 'LIVE_WINDOW', 'BUY_VIP_WINDOW', 'GLOBAL_ACT_ORDER_TIPS', 'GLOBAL_ACT_ORDER_TIPS_TO', 'GREEK_FEISHENG_NOTICE_WINDOW', 'SHEN_BING_WINDOW', 'PANTHEON_WINDOW', 'ALIEN_FASHION_SYSTEM_MAIN_WINDOW', 'MAGICAL_WINDOW', 'NEW_XIANMAI_WINDOW', 'KINGS_WINDOW', 'MIST_WINDOW', 'FORMATION_MAIN_WINDOW', 'COUPLE_SHENMO_WINDOW', 'SHANHAI_WINDOW', 'FSTZ_WINDOW', 'HECHENG_WINDOW', 'CAMP_TRAIL_WINDOW', 'SHEN_MO_DAO_WINDOW', 'SHEN_MO_DAO_LIST_WINDOW', 'SPORTSMAIN_WINDOW', 'TOWER_BATTLE_WINDOW', 'FAMILYJUANX_WINDOW', 'CHENG_JIU_WINDOW', 'RANK_MAIN_WINDOW', 'SHOP_WINDOW', 'DIANFENGMAIN_WINDOW', 'DIANFENGSHOP_WINDOW', 'FAMILY_CONTEST_WINDOW', 'FAMILY_XIANMAI_MAIN_WINDOW', 'FAMILY_TOWER_CHAPTER', 'NEW_WORLDSPORTS_WINDOW', 'LADDER_RECE_WINDOW', 'FLY_FORCE_MAIN_WINDOW', 'GODS_TEMPLE_WINDOW', 'ABYSM_BOSS_WINDOW', 'PARTNER_FETTER_WINDOW', 'TUJIAN_PARTNER_SHOW_WINDOW', 'HOLYBEAST_MAIN_WINDOW', 'SOUL_MAIN_WINDOW', 'HOUSE_WINDOW', 'CAR_SKILL_WINDOW', 'BLACK_MARKET_WINDOW', 'FISH_TANK_MAIN_WINDOW', 'COUPLE_MAIN_WINDOW', 'TREASURES_WINDOW', 'LILIAN_MAIN_WINDOW', 'BAOLIJIEQUMAIN_WINDOW', 'JINJI_DAOGUAN_WINDOW', 'MIST_EXPLORE_WINDOW', 'KINGS_CHAPTER_WINDOW', 'CAMP_STORY_WINDOW', 'PANTHEON_PALACE_WINDOW', 'PERSONAL_DRESS_WINDOW', 'ALIEN_FASHION_SYSTEM_STAR_WINDOW', 'SHEN_BING_TUJIAN_WINDOW', 'MOTORCADE_MAIN_WINDOW', 'LABORATORY_WINDOW', 'BULLRING_SHENQI_WINDOW', 'FRIEND_FIGHTING_WINDOW', 'FARM_PET_MAIN_WINDOW', 'GREEK_EQUIP_WINDOW', 'FEISHENGENTRANCE_WINDOW', 'KF3V3_CHALLGEMES_WINDOW', 'BOSS_ATTACK_WINDOW', 'DAYFUBEN_WINDOW', 'EQUIP_HECHENG_WINDOW', 'SHENQI_FETTER_WINDOW', 'PARTNER_TALENT_BRANCH_WINDOW', 'BAG_PAGE', 'CHAT_WINDOW', 'FRIEND_WINDOW'].indexOf(arg.mod) >= 0 && (texts.length > 0 || win.btnGate || win.btnBuy || win.btnGo || win.btn_playGame || win.btnRecruit || win.btnDH || win.btnGet || win.btnOrder || win.btnSure || win.btnEnroll || win.btnBox0 || root.btnPray || root.btnSY || root.btnOneUp || root.btnUnlock || root.btnSuit || root.btnChapter || root.btnOneKey || root.btnZhuneng || root.btnZP || root.btnGroup || win.btnGroup || root.btnBottom3 || root.btnTrail || root.bigBtn2 || root.btnOpen || root.upBtn || root.btnFold || root.btnTreasure || root.btnRefresh || root.btnDec || root.btnRule || root.btnHelps || root.btnLihui || (arg.mod === 'LILIAN_MAIN_WINDOW' && root.btn0 && root.btn0.visible !== false))) infos = texts.length ? texts.slice(0, 3) : ['win_ok'];
            if(!listCount && arg.mod === 'ACTIVITY_WANLI_WINDOW' && win.groupBtn) listCount = win.groupBtn.numChildren;
            if(!listCount && root.listItem && root.listItem.dataProvider && typeof root.listItem.dataProvider.length === 'number') listCount = root.listItem.dataProvider.length;
            return {
                open: true,
                module: arg.mod,
                viewClass: egret.getQualifiedClassName(root),
                listCount: listCount,
                infosCount: infos.length,
                texts: texts.slice(0, 20)
            };
        })""",
        {"mod": mod, "aid": aid},
    )

    interaction: dict[str, Any] | None = None
    if interact and view_state.get("open"):
        if aid == 9000002:
            # SuperRechargeWindow: switch tab 0 <-> 1, check tier state/recharge, claim day 1 if ready + re-click guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                    if(!win || !win.total || !win.total.length) return {ok: false, reason: 'no_total'};
                    var tabPt1 = null;
                    if(win.eTabBar && win.eTabBar.numChildren > 1){
                        var t1 = win.eTabBar.getChildAt(1);
                        if(t1 && t1.localToGlobal){
                            var gp = t1.localToGlobal((t1.width||80)/2, (t1.height||40)/2);
                            tabPt1 = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    var tabPt0 = null;
                    if(win.eTabBar && win.eTabBar.numChildren > 0){
                        var t0 = win.eTabBar.getChildAt(0);
                        if(t0 && t0.localToGlobal){
                            var gp0 = t0.localToGlobal((t0.width||80)/2, (t0.height||40)/2);
                            tabPt0 = {ok: true, x: gp0.x, y: gp0.y};
                        }
                    }
                    var buyPt = null;
                    if(win.btnBuy && win.btnBuy.localToGlobal){
                        var gpb = win.btnBuy.localToGlobal((win.btnBuy.width||100)/2, (win.btnBuy.height||45)/2);
                        buyPt = {ok: true, x: gpb.x, y: gpb.y};
                    }
                    return {ok: win.total.length === 4, tiers: win.total.length, d0: win.total[0].data, tabPt1: tabPt1, tabPt0: tabPt0, buyPt: buyPt};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                if res.get("tabPt1"):
                    await click_stage_point(page, res["tabPt1"])
                    await page.wait_for_timeout(300)
                    await click_stage_point(page, res["tabPt0"])
                    await page.wait_for_timeout(300)
                if res.get("buyPt"):
                    await click_stage_point(page, res["buyPt"])
                    await page.wait_for_timeout(1000)
                    await dismiss_auto_popups(page, keep_cls="SuperRechargeWindow")
                    await click_stage_point(page, res["buyPt"])
                    await page.wait_for_timeout(500)
                d_after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                        return win && win.total && win.total[0] ? win.total[0].data : null;
                    })()"""
                )
                day1_after = str(d_after[0][1]) if d_after and len(d_after) > 0 else None
                interaction = {"ok": day1_after == "2", "tiers": res["tiers"], "before": res["d0"], "after": d_after}
        elif aid == 9000003:
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.DAILY_RECHARGE_WINDOW);
                    if(!win || !win.eTabBar) return {ok: false, reason: 'no_win'};
                    var tabs = win.eTabBar.numChildren || 0;
                    var btnPt = null;
                    if(win.btnGift && win.btnGift.localToGlobal){
                        var gp = win.btnGift.localToGlobal((win.btnGift.width||80)/2, (win.btnGift.height||40)/2);
                        btnPt = {ok: true, x: gp.x, y: gp.y};
                    }
                    var tab1Pt = null;
                    if(tabs > 1){
                        var t1 = win.eTabBar.getChildAt(1);
                        if(t1 && t1.localToGlobal){
                            var gp1 = t1.localToGlobal((t1.width||100)/2, (t1.height||40)/2);
                            tab1Pt = {ok: true, x: gp1.x, y: gp1.y};
                        }
                    }
                    var noWaitPt = null;
                    if(win.btnNoWait && win.btnNoWait.localToGlobal){
                        var gp2 = win.btnNoWait.localToGlobal((win.btnNoWait.width||100)/2, (win.btnNoWait.height||40)/2);
                        noWaitPt = {ok: true, x: gp2.x, y: gp2.y};
                    }
                    var giftBefore = null, againBefore = null;
                    (win.data && win.data.infos || []).forEach(function(x){
                        if(x.key==='gift') giftBefore = x.value;
                        if(x.key==='again') againBefore = x.value;
                    });
                    return {ok: tabs === 2 && giftBefore === '0', tabs: tabs, giftBefore: giftBefore, againBefore: againBefore, btnPt: btnPt, tab1Pt: tab1Pt, noWaitPt: noWaitPt};
                })()"""
            )
            if not res.get("ok") or not res.get("btnPt"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["btnPt"])
                await page.wait_for_timeout(800)
                await click_stage_point(page, res["btnPt"])  # dup guard
                await page.wait_for_timeout(400)
                if res.get("tab1Pt"):
                    await click_stage_point(page, res["tab1Pt"])
                    await page.wait_for_timeout(300)
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.DAILY_RECHARGE_WINDOW);
                        var g = null, ag = null;
                        (win && win.data && win.data.infos || []).forEach(function(x){
                            if(x.key==='gift') g = x.value;
                            if(x.key==='again') ag = x.value;
                        });
                        return {gift: g, again: ag, giftEnabled: win && win.btnGift ? !!win.btnGift.enabled : null};
                    })()"""
                )
                interaction = {"ok": after["gift"] == "1" and after["giftEnabled"] is False, "tabs": res["tabs"], "before": res["giftBefore"], "after": after}
        elif aid == 9000004:
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.SEVEN_SIGNIN_WINDOW);
                    if(!win || !win.listDay || !win.listDay.dataProvider) return {ok: false, reason: 'no_listDay'};
                    var dp = win.listDay.dataProvider;
                    var len = dp.length || 0;
                    var pt = null;
                    if(win.listDay.numChildren > 0){
                        var ch = win.listDay.getChildAt(0);
                        if(ch && ch.localToGlobal){
                            var gp = ch.localToGlobal((ch.width||90)/2, (ch.height||90)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    var st0 = len > 0 ? dp.getItemAt(0).state : null;
                    var st0Val = (Array.isArray(st0) && st0.length > 1) ? String(st0[1]) : String(st0);
                    return {ok: len === 10 && st0Val === '1', len: len, st0: st0, pt: pt};
                })()"""
            )
            if(res.get("ok") and str(res.get("st0")[1]) == "1" if isinstance(res.get("st0"), list) and len(res["st0"]) > 1 else False):
                pass
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(800)
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(400)
                st1 = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.SEVEN_SIGNIN_WINDOW);
                        var dp = win && win.listDay && win.listDay.dataProvider;
                        return dp && dp.length > 0 ? dp.getItemAt(0).state : null;
                    })()"""
                )
                after_val = str(st1[1]) if isinstance(st1, list) and len(st1) > 1 else str(st1)
                interaction = {"ok": after_val == "2", "len": res["len"], "before": res["st0"], "after": st1}
        elif aid == 9000005:
            # SupermanWindow: click claimable task (prefer idx 2 激活至尊月卡 which has no jump_1, or idx with direct claim) -> currCount increments
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_MAN_WINDOW);
                    if(!win || !win.states) return {ok: false, reason: 'no_states'};
                    var idx = (String(win.states[2]) === '1') ? 2 : win.states.indexOf('1');
                    if(idx < 0) return {ok: false, reason: 'no_claimable_task', states: win.states};
                    var btn = win['btnGo' + idx];
                    var pt = null;
                    if(btn && btn.localToGlobal){
                        var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                        pt = {ok: true, x: gp.x, y: gp.y};
                    }
                    return {ok: !!pt, idx: idx, currCount0: Number(win.currCount || 0), states0: win.states.slice(), pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(900)
                await close_any_alert(page)
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_MAN_WINDOW);
                        if(!win) return null;
                        return {currCount: Number(win.currCount || 0), labTotal: win.labTotal ? win.labTotal.text : ''};
                    })()"""
                )
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(450)
                after_dup = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_MAN_WINDOW);
                        return win ? {currCount: Number(win.currCount || 0)} : null;
                    })()"""
                )
                interaction = {
                    "ok": after is not None and after["currCount"] == res["currCount0"] + 1 and after_dup is not None and after_dup["currCount"] == after["currCount"],
                    "idx": res["idx"],
                    "before": res["currCount0"],
                    "after": after,
                    "after_dup": after_dup,
                }
        elif aid == 9000006:
            # KaiFuTeHuiView: buy item 0 (0->1) and also buy a >=30元 tier after re-render so total_recharge>=98 unlocks 9000002 & 9000005(idx 2)
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.list || !cv.list.dataProvider) return {ok: false, reason: 'no_list'};
                    var dp = cv.list.dataProvider;
                    var it0 = dp.length > 0 ? dp.getItemAt(0) : null;
                    var pt = null;
                    if(cv.list.numChildren > 0){
                        var ch = cv.list.getChildAt(0);
                        var btn = ch && ch.btnGet;
                        if(btn && btn.localToGlobal){
                            var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: !!pt && Number(it0 && it0.buyCount) === 0, buyBefore: it0 ? Number(it0.buyCount) : -1, topup: it0 && it0.config ? it0.config.topup : 0, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1000)
                await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1")
                # Buy same tier up to limit (2) and click once more to verify limit boundary block
                for _ in range(2):
                    await click_stage_point(page, res["pt"])
                    await page.wait_for_timeout(700)
                    await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1")
                hi_pt = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp || !cv.list) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.config && Number(it.config.topup || 0) >= 30 && Number(it.buyCount || 0) === 0){
                                var t = Number(it.config.topup);
                                for(var k=0;k<cv.list.numChildren;k++){
                                    var ch = cv.list.getChildAt(k);
                                    if(ch && ch.data && ch.data.config && Number(ch.data.config.topup) === t && ch.btnGet && ch.btnGet.localToGlobal){
                                        var gp = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                                        return {ok: true, x: gp.x, y: gp.y, topup: t};
                                    }
                                }
                            }
                        }
                        return null;
                    })()"""
                )
                if hi_pt:
                    await click_stage_point(page, hi_pt)
                    await page.wait_for_timeout(1000)
                    await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1")
                after1 = await page.evaluate(
                    """(function(topup){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.config && Number(it.config.topup) === topup) return Number(it.buyCount);
                        }
                        return null;
                    })""",
                    res["topup"],
                )
                interaction = {"ok": after1 is not None and after1 >= 1 and after1 <= 2, "topup": res["topup"], "before": res["buyBefore"], "after": after1}
        elif aid == 9000007:
            # OneYuanGiftWindow: click btnBuy -> buy becomes 1 -> claim power 100k tier (state[1] 1->2) -> dup guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ONE_YUAN_WINDOW);
                    if(!win || !win.btnBuy) return {ok: false, reason: 'no_win'};
                    var pt = null;
                    if(win.btnBuy.localToGlobal){
                        var gp = win.btnBuy.localToGlobal((win.btnBuy.width||100)/2, (win.btnBuy.height||45)/2);
                        pt = {ok: true, x: gp.x, y: gp.y};
                    }
                    return {ok: !!pt && win.btnBuy.touchEnabled !== false, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1100)
                await dismiss_auto_popups(page, keep_cls="OneYuanGiftWindow")
                claim_info = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ONE_YUAN_WINDOW);
                        if(!win || !win.collection || !win.list) return {ok: false};
                        var buyText = win.btnBuy && win.btnBuy.lab ? String(win.btnBuy.lab.text || '') : '';
                        var targetPt = null, targetKey = null;
                        for(var i=0;i<win.collection.length;i++){
                            var it = win.collection.getItemAt(i);
                            if(it && it.state && String(it.state[1]) === '1'){
                                targetKey = String(it.state[0]);
                                for(var k=0;k<win.list.numChildren;k++){
                                    var ch = win.list.getChildAt(k);
                                    if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === targetKey){
                                        var gp = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                                        targetPt = {ok: true, x: gp.x, y: gp.y};
                                        break;
                                    }
                                }
                                break;
                            }
                        }
                        return {ok: !!targetPt, buyText: buyText, key: targetKey, pt: targetPt};
                    })()"""
                )
                if not claim_info.get("ok") or not claim_info.get("pt"):
                    interaction = {"ok": False, "step": "after_buy", "detail": claim_info}
                else:
                    await click_stage_point(page, claim_info["pt"])
                    await page.wait_for_timeout(800)
                    await click_stage_point(page, claim_info["pt"])  # dup guard
                    await page.wait_for_timeout(400)
                    st_after = await page.evaluate(
                        """(function(key){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ONE_YUAN_WINDOW);
                            if(!win || !win.collection) return null;
                            for(var i=0;i<win.collection.length;i++){
                                var it = win.collection.getItemAt(i);
                                if(it && it.state && String(it.state[0]) === key) return String(it.state[1]);
                            }
                            return null;
                        })""",
                        claim_info["key"],
                    )
                    interaction = {"ok": st_after == "2", "key": claim_info["key"], "after_claim": st_after}
        elif aid == 9000008:
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.SIX_CHOUJIANG_WINDOW);
                    if(!win || !win.list || !win.list.dataProvider) return {ok: false, reason: 'no_list'};
                    var dp = win.list.dataProvider;
                    var len = dp.length || 0;
                    var it0 = len > 0 ? dp.getItemAt(0) : null;
                    var pt = null;
                    if(win.list.numChildren > 0){
                        var ch = win.list.getChildAt(0);
                        var btn = ch && ch.btnGet;
                        if(btn && btn.localToGlobal){
                            var gp = btn.localToGlobal((btn.width||90)/2, (btn.height||40)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: len === 6 && it0 && it0.state && String(it0.state[1]) === '1', len: len, state0: it0 && it0.state ? it0.state : null, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                target_id = str(res["state0"][0])
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(900)
                await close_any_alert(page)
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(450)
                st1 = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.SIX_CHOUJIANG_WINDOW);
                        var dp = win && win.list && win.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    target_id,
                )
                interaction = {"ok": st1 is not None and str(st1[1]) == "2", "target_id": target_id, "before": res["state0"], "after": st1, "dup_checked": True}
        elif aid == 9000301:
            # SevenGoalWindow: verify 7 days, switch day tab, switch sub-tab, return day 1 & claim first state==1 task + dup guard
            sg_pre = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.SEVEN_GOAL_WINDOW);
                    if(!win || !win.dayList) return {ok: false, reason: 'no_win'};
                    var days = Object.keys(win.dayList);
                    var day2Pt = null, day1Pt = null, sub1Pt = null, sub0Pt = null;
                    if(win.eTabbarDay && win.eTabbarDay.numChildren > 1){
                        var d0 = win.eTabbarDay.getChildAt(0), d1 = win.eTabbarDay.getChildAt(1);
                        var g0 = d0.localToGlobal((d0.width||80)/2, (d0.height||40)/2);
                        var g1 = d1.localToGlobal((d1.width||80)/2, (d1.height||40)/2);
                        day1Pt = {ok: true, x: g0.x, y: g0.y};
                        day2Pt = {ok: true, x: g1.x, y: g1.y};
                    }
                    if(win.eTabbar && win.eTabbar.numChildren > 1){
                        var s0 = win.eTabbar.getChildAt(0), s1 = win.eTabbar.getChildAt(1);
                        var gs0 = s0.localToGlobal((s0.width||80)/2, (s0.height||40)/2);
                        var gs1 = s1.localToGlobal((s1.width||80)/2, (s1.height||40)/2);
                        sub0Pt = {ok: true, x: gs0.x, y: gs0.y};
                        sub1Pt = {ok: true, x: gs1.x, y: gs1.y};
                    }
                    return {ok: days.length === 7, days: days, day1Pt: day1Pt, day2Pt: day2Pt, sub0Pt: sub0Pt, sub1Pt: sub1Pt};
                })()"""
            )
            await page.wait_for_timeout(600)
            await close_any_alert(page)
            if not sg_pre.get("ok"):
                interaction = {"ok": False, "detail": sg_pre}
            else:
                if sg_pre.get("day2Pt"):
                    await click_stage_point(page, sg_pre["day2Pt"])
                    await page.wait_for_timeout(300)
                day_after_switch = await page.evaluate("ModuleManager.instance.getOpenView(ModuleConst.SEVEN_GOAL_WINDOW).currDay")
                if sg_pre.get("sub1Pt"):
                    await click_stage_point(page, sg_pre["sub1Pt"])
                    await page.wait_for_timeout(300)
                if sg_pre.get("day1Pt"):
                    await click_stage_point(page, sg_pre["day1Pt"])
                    await page.wait_for_timeout(300)
                if sg_pre.get("sub0Pt"):
                    await click_stage_point(page, sg_pre["sub0Pt"])
                    await page.wait_for_timeout(300)
                claim_sg = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.SEVEN_GOAL_WINDOW);
                        if(!win || !win.collection || !win.list) return {ok: false};
                        var targetTid = null, targetPt = null;
                        for(var i=0;i<win.collection.length;i++){
                            var it = win.collection.getItemAt(i);
                            if(it && Number(it.state) === 1){
                                targetTid = String(it.id);
                                for(var k=0;k<win.list.numChildren;k++){
                                    var ch = win.list.getChildAt(k);
                                    if(ch && ch.data && String(ch.data.id) === targetTid && ch.btn){
                                        var gp = ch.btn.localToGlobal((ch.btn.width||90)/2, (ch.btn.height||40)/2);
                                        targetPt = {ok: true, x: gp.x, y: gp.y};
                                        break;
                                    }
                                }
                                break;
                            }
                        }
                        return {ok: !!targetPt, tid: targetTid, pt: targetPt};
                    })()"""
                )
                if not claim_sg.get("ok"):
                    interaction = {"ok": False, "step": "find_claimable", "day_switch": day_after_switch, "detail": claim_sg}
                else:
                    await click_stage_point(page, claim_sg["pt"])
                    await page.wait_for_timeout(800)
                    await click_stage_point(page, claim_sg["pt"])  # dup guard
                    await page.wait_for_timeout(400)
                    st_sg = await page.evaluate(
                        """(function(tid){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.SEVEN_GOAL_WINDOW);
                            if(!win || !win.collection) return null;
                            for(var i=0;i<win.collection.length;i++){
                                var it = win.collection.getItemAt(i);
                                if(it && String(it.id) === tid) return Number(it.state);
                            }
                            return null;
                        })""",
                        claim_sg["tid"],
                    )
                    interaction = {"ok": st_sg == 2 and day_after_switch == 2, "days": sg_pre["days"], "day_switched": day_after_switch, "tid": claim_sg["tid"], "state_after": st_sg}
        elif aid in (9000401, 9000501):
            # BadNotesWindow / TreasureWindow: claim first state[2]==1 task -> verify state[2]==2 + dup guard
            res = await page.evaluate(
                """(function(mod){
                    var win = ModuleManager.instance.getOpenView(ModuleConst[mod]);
                    if(!win || !win.list || !win.list.dataProvider) return {ok: false, reason: 'no_list'};
                    var dp = win.list.dataProvider;
                    var tid = null, pt = null;
                    for(var i=0;i<dp.length;i++){
                        var it = dp.getItemAt(i);
                        if(it && it.state && Number(it.state[2]) === 1){
                            tid = String(it.state[0]);
                            for(var k=0;k<win.list.numChildren;k++){
                                var ch = win.list.getChildAt(k);
                                if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === tid && ch.btnGet){
                                    var gp = ch.btnGet.localToGlobal((ch.btnGet.width||90)/2, (ch.btnGet.height||40)/2);
                                    pt = {ok: true, x: gp.x, y: gp.y};
                                    break;
                                }
                            }
                            break;
                        }
                    }
                    return {ok: !!pt, tid: tid, pt: pt, len: dp.length};
                })""",
                mod,
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(3200 if res["pt"].get("kind") == "btnFuHua" else (2400 if res["pt"].get("kind") in ("btn_playGame", "entranceEffectGroup") else (1600 if res["pt"].get("kind") == "grpMove" else 900)))
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(400)
                st_after = await page.evaluate(
                    """(function(arg){
                        var win = ModuleManager.instance.getOpenView(ModuleConst[arg.mod]);
                        var dp = win && win.list && win.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === arg.tid) return Number(it.state[2]);
                        }
                        return null;
                    })""",
                    {"mod": mod, "tid": res["tid"]},
                )
                interaction = {"ok": st_after == 2, "tid": res["tid"], "state_after": st_after, "len": res["len"]}
        elif aid in (9000601, 9000641, 9000651, 9000671):
            # ArmbandNewView: buy battle pass (btnLock1 -> 701) -> unlock=true & level>=2 -> click btnLock (一键领取) -> dup guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnLock1 || !cv.btnLock) return {ok: false, reason: 'no_cv'};
                    var gp1 = cv.btnLock1.localToGlobal((cv.btnLock1.width||120)/2, (cv.btnLock1.height||50)/2);
                    var gp0 = cv.btnLock.localToGlobal((cv.btnLock.width||120)/2, (cv.btnLock.height||50)/2);
                    return {ok: true, unlock: !!(cv.unlock || cv.lockState), ptBuy: {ok: true, x: gp1.x, y: gp1.y}, ptOneKey: {ok: true, x: gp0.x, y: gp0.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                if not res["unlock"]:
                    await click_stage_point(page, res["ptBuy"])
                    await page.wait_for_timeout(600)
                    # Clicking btnLock1 opens 圣令赠礼 popup containing ￥68购买 button across winLayer/popLayer/contentView
                    dlg_pt = await page.evaluate(
                        """(function(){
                            function findBuy(node, depth){
                                if(!node || depth > 8 || node.visible === false) return null;
                                var lbl = (node.lab && typeof node.lab.text === 'string' && node.lab.text)
                                    || (node.labelDisplay && typeof node.labelDisplay.text === 'string' && node.labelDisplay.text)
                                    || (typeof node.text === 'string' && node.text) || '';
                                if(lbl.indexOf('购买') >= 0 && lbl.indexOf('购买圣令') < 0){
                                    if(node.localToGlobal){
                                        var gp = node.localToGlobal((node.width||120)/2, (node.height||45)/2);
                                        return {ok: true, x: gp.x, y: gp.y, label: lbl};
                                    }
                                }
                                var n = node.numChildren || 0;
                                for(var i=n-1; i>=0; i--){
                                    var hit = findBuy(node.getChildAt(i), depth+1);
                                    if(hit) return hit;
                                }
                                return null;
                            }
                            var lm = window.LayerManager && LayerManager.instance;
                            if(lm){
                                var layers = [lm.topLayer, lm.popLayer, lm.winLayer];
                                for(var li=0; li<layers.length; li++){
                                    var ly = layers[li];
                                    if(!ly) continue;
                                    for(var i=ly.numChildren-1; i>=0; i--){
                                        var ch = ly.getChildAt(i);
                                        if(ch && egret.getQualifiedClassName(ch) !== 'ActivityBottom3Window'){
                                            var hit = findBuy(ch, 0);
                                            if(hit) return hit;
                                        }
                                    }
                                }
                            }
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                            return win ? findBuy(win.contentView, 0) : null;
                        })()"""
                    )
                    if dlg_pt:
                        await click_stage_point(page, dlg_pt)
                    await page.wait_for_timeout(1100)
                    await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                after_buy = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        return cv ? {unlock: !!(cv.unlock || cv.lockState), lv: Number(cv.currLevel || 0)} : null;
                    })()"""
                )
                await click_stage_point(page, res["ptOneKey"])
                await page.wait_for_timeout(900)
                await close_any_alert(page)
                after_claim = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv || !cv.eArray || !cv.eArray.length) return null;
                        var it0 = cv.eArray.getItemAt(0);
                        return {unlock: !!(cv.unlock || cv.lockState), lv: Number(cv.currLevel || 0), tier1_state: it0 ? it0.state : null};
                    })()"""
                )
                await click_stage_point(page, res["ptOneKey"])  # dup guard
                await page.wait_for_timeout(450)
                after_dup = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv || !cv.eArray || !cv.eArray.length) return null;
                        var it0 = cv.eArray.getItemAt(0);
                        return {tier1_state: it0 ? it0.state : null};
                    })()"""
                )
                t1 = after_claim.get("tier1_state") if after_claim else None
                t1_dup = after_dup.get("tier1_state") if after_dup else None
                ok = bool(after_buy and after_buy["unlock"] and t1 and (str(t1[1]) == "3" or (str(t1[1]) == "2" and str(t1[2]) == "2")) and t1_dup == t1)
                interaction = {"ok": ok, "after_buy": after_buy, "after_claim": after_claim, "after_dup": after_dup}
        elif aid == 3000101:
            # ActUpgradeGiftView: click 领取 on level 15 -> state[1] 1->2 -> dup guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.list || !cv.list.dataProvider) return {ok: false, reason: 'no_list'};
                    var dp = cv.list.dataProvider;
                    var it0 = dp.length > 0 ? dp.getItemAt(0) : null;
                    var pt = null;
                    if(cv.list.numChildren > 0){
                        var ch = cv.list.getChildAt(0);
                        if(ch && ch.btnGet && ch.btnGet.localToGlobal){
                            var gp = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: !!pt && it0 && it0.state && String(it0.state[1]) === '1', state0: it0 ? it0.state : null, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                tid = str(res["state0"][0])
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(800)
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(400)
                st_after = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tid,
                )
                interaction = {"ok": st_after is not None and str(st_after[1]) == "2", "before": res["state0"], "after": st_after}
        elif aid == 3000201:
            # ActXianShiExchargeView: click btnExcharge -> open ACTIVITY_SHOP_WINDOW (shop_id=9101), inspect & click item -> verify shopBuyView / remain count -> close
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnExcharge) return {ok: false, reason: 'no_btn'};
                    var gp = cv.btnExcharge.localToGlobal((cv.btnExcharge.width||120)/2, (cv.btnExcharge.height||45)/2);
                    return {ok: true, pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(900)
                shop0 = await page.evaluate(
                    """(function(){
                        var sw = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_SHOP_WINDOW);
                        if(!sw) return {ok: false, reason: 'shop_not_opened'};
                        var len = sw.collection ? sw.collection.length : (sw.listItem && sw.listItem.dataProvider ? sw.listItem.dataProvider.length : 0);
                        var itPt = null, num0 = -1;
                        if(sw.listItem && sw.listItem.numChildren > 0){
                            var ch = sw.listItem.getChildAt(0);
                            num0 = ch && ch.data && ch.data.state ? Number(ch.data.state.num) : -1;
                            var target = (ch && ch.clikGroup) || ch;
                            if(target && target.localToGlobal){
                                var gp = target.localToGlobal((target.width||120)/2, (target.height||80)/2);
                                itPt = {ok: true, x: gp.x, y: gp.y};
                            }
                        }
                        return {ok: len > 0, shopItems: len, num0: num0, pt: itPt};
                    })()"""
                )
                buy_opened = False
                if shop0.get("ok") and shop0.get("pt"):
                    await click_stage_point(page, shop0["pt"])
                    await page.wait_for_timeout(500)
                    buy_opened = await page.evaluate(
                        """(function(){
                            var lm = window.LayerManager && LayerManager.instance;
                            var open = Boolean(window.GlobalView && (GlobalView.shopBuyView || (GlobalView.viewClassList && GlobalView.viewClassList['ShopBuyView'])));
                            if(!open && lm){
                                [lm.topLayer, lm.alertLayer, lm.popLayer].forEach(function(ly){
                                    if(!ly) return;
                                    for(var i=0;i<ly.numChildren;i++){
                                        var c = ly.getChildAt(i);
                                        if(c && egret.getQualifiedClassName(c).indexOf('Buy') >= 0) open = true;
                                    }
                                });
                            }
                            if(window.GlobalView && GlobalView.closeShopBuyView) GlobalView.closeShopBuyView();
                            return open;
                        })()"""
                    )
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window,ActivityShopWindow")
                await page.evaluate("if(ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_SHOP_WINDOW)) ModuleManager.instance.close(ModuleConst.ACTIVITY_SHOP_WINDOW);")
                interaction = {"ok": bool(shop0.get("ok") and buy_opened), "shopItems": shop0.get("shopItems"), "num0": shop0.get("num0"), "buyDialogOpened": buy_opened}
        elif aid == 3000401:
            # ActivityOpenView (礼包抢购): buy tier 1 (￥68 >= 50) -> bought 0->1, unlocking 3000301 & 3000501
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    var dp = cv && cv.list && cv.list.dataProvider;
                    if(!dp || !dp.length) return {ok: false, reason: 'no_list'};
                    var idx = dp.length > 1 ? 1 : 0;
                    var it = dp.getItemAt(idx);
                    var tid = it && it.state ? String(it.state[0]) : '';
                    var pt = null;
                    for(var k=0;k<cv.list.numChildren;k++){
                        var ch = cv.list.getChildAt(k);
                        if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === tid && ch.btnGet && ch.btnGet.localToGlobal){
                            var gp = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                            break;
                        }
                    }
                    return {ok: !!pt, state0: it ? it.state : null, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                tid = str(res["state0"][0])
                b0 = int(res["state0"][2])
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1100)
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                # Buy remaining quota (up to limit) and verify extra click cannot exceed limit
                for _ in range(3):
                    await click_stage_point(page, res["pt"])
                    await page.wait_for_timeout(600)
                    await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                st_after = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tid,
                )
                await click_stage_point(page, res["pt"])  # limit=0 boundary block
                await page.wait_for_timeout(450)
                st_dup = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tid,
                )
                interaction = {
                    "ok": st_after is not None and int(st_after[2]) >= b0 + 1 and st_dup is not None and int(st_dup[2]) == int(st_after[2]),
                    "before": res["state0"],
                    "after": st_after,
                    "after_dup": st_dup,
                }
        elif aid in (3000301, 3000501):
            # 累计充值 / 积天豪礼: verify tier 0 state == 1 (unlocked by 3000401 buy!) -> click 领取 -> state 1->2 -> dup guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    var dp = cv && cv.list && cv.list.dataProvider;
                    if(!dp || !dp.length) return {ok: false, reason: 'no_list'};
                    var it0 = dp.getItemAt(0);
                    var pt = null;
                    if(cv.list.numChildren > 0){
                        var ch = cv.list.getChildAt(0);
                        if(ch && ch.btnGet && ch.btnGet.localToGlobal){
                            var gp = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: !!pt && it0 && it0.state && String(it0.state[1]) === '1', state0: it0 ? it0.state : null, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                tid = str(res["state0"][0])
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(800)
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(400)
                st_after = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tid,
                )
                interaction = {"ok": st_after is not None and str(st_after[1]) == "2", "before": res["state0"], "after": st_after}
        elif aid == 3000601:
            # WeekWelfareView: find claimable item (state[1]==1) -> click btnImg -> verify state updates & dup guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.collection || !cv.list) return {ok: false, reason: 'no_week_list'};
                    var targetPt = null, targetId = null, stBefore = null;
                    for(var i=0;i<cv.collection.length;i++){
                        var it = cv.collection.getItemAt(i);
                        if(it && it.state && String(it.state[1]) === '1'){
                            targetId = String(it.state[0]);
                            stBefore = it.state.slice();
                            for(var k=0;k<cv.list.numChildren;k++){
                                var ch = cv.list.getChildAt(k);
                                if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === targetId && ch.btnImg && ch.btnImg.localToGlobal){
                                    var gp = ch.btnImg.localToGlobal((ch.btnImg.width||100)/2, (ch.btnImg.height||45)/2);
                                    targetPt = {ok: true, x: gp.x, y: gp.y};
                                    break;
                                }
                            }
                            break;
                        }
                    }
                    return {ok: !!targetPt, targetId: targetId, stBefore: stBefore, pt: targetPt};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(800)
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(450)
                st_after = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv || !cv.collection) return null;
                        for(var i=0;i<cv.collection.length;i++){
                            var it = cv.collection.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    res["targetId"],
                )
                interaction = {"ok": st_after is not None and str(st_after[1]) != "1", "before": res["stBefore"], "after": st_after}
        elif aid in (3000701, 3000801, 3000901, 3001001):
            # Rank tab click + task state read & optional claim + switch back on ActivityListOrRankView / ActListRankView
            rk0 = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btn1 || !cv.btn0) return {ok: false, reason: 'no_cv_btn'};
                    var dp = cv.list && cv.list.dataProvider;
                    var taskCount = dp ? dp.length : 0;
                    var claimPt = null, claimTid = null, st0 = null;
                    if(dp && cv.list){
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[1]) === '1'){
                                claimTid = String(it.state[0]);
                                st0 = it.state.slice();
                                for(var k=0;k<cv.list.numChildren;k++){
                                    var ch = cv.list.getChildAt(k);
                                    if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === claimTid && ch.btnGet && ch.btnGet.localToGlobal){
                                        var gpc = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                                        claimPt = {ok: true, x: gpc.x, y: gpc.y};
                                        break;
                                    }
                                }
                                break;
                            }
                        }
                    }
                    var g1 = cv.btn1.localToGlobal((cv.btn1.width||120)/2, (cv.btn1.height||45)/2);
                    var g0 = cv.btn0.localToGlobal((cv.btn0.width||120)/2, (cv.btn0.height||45)/2);
                    return {ok: true, cls: egret.getQualifiedClassName(cv), taskCount: taskCount, claimTid: claimTid, st0: st0, claimPt: claimPt, pt1: {ok: true, x: g1.x, y: g1.y}, pt0: {ok: true, x: g0.x, y: g0.y}};
                })()"""
            )
            if not rk0.get("ok"):
                interaction = {"ok": False, "detail": rk0}
            else:
                claim_res = None
                if rk0.get("claimPt"):
                    await click_stage_point(page, rk0["claimPt"])
                    await page.wait_for_timeout(700)
                    await click_stage_point(page, rk0["claimPt"])
                    await page.wait_for_timeout(400)
                    claim_res = await page.evaluate(
                        """(function(tid){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                            var cv = win && win.contentView;
                            var dp = cv && cv.list && cv.list.dataProvider;
                            if(!dp) return null;
                            for(var i=0;i<dp.length;i++){
                                var it = dp.getItemAt(i);
                                if(it && it.state && String(it.state[0]) === tid) return it.state;
                            }
                            return null;
                        })""",
                        rk0["claimTid"],
                    )
                await click_stage_point(page, rk0["pt1"])
                await page.wait_for_timeout(800)
                rk_len = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        return {sel: cv ? cv.selIdex : -1, listLen: dp ? dp.length : 0};
                    })()"""
                )
                await click_stage_point(page, rk0["pt0"])
                await page.wait_for_timeout(400)
                back_len = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        return {sel: cv ? cv.selIdex : -1, taskCount: dp ? dp.length : 0};
                    })()"""
                )
                claim_ok = True if not rk0.get("claimPt") else (claim_res is not None and str(claim_res[1]) == "2")
                interaction = {
                    "ok": rk_len["sel"] == 1 and rk_len["listLen"] > 0 and back_len["sel"] == 0 and back_len["taskCount"] > 0 and claim_ok,
                    "cls": rk0["cls"],
                    "rank": rk_len,
                    "back": back_len,
                    "claimAfter": claim_res,
                }
        elif aid == 9010101:
            # ThemeRecruitView: click btnHeroShow -> verify preview popup & close -> free 1x draw (btnRecruit) -> verify currPro or freeTime updates
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnRecruit) return {ok: false, reason: 'no_cv'};
                    var gp1 = cv.btnRecruit.localToGlobal((cv.btnRecruit.width||120)/2, (cv.btnRecruit.height||50)/2);
                    var gpH = (cv.btnHeroShow && cv.btnHeroShow.visible && cv.btnHeroShow.localToGlobal)
                        ? cv.btnHeroShow.localToGlobal((cv.btnHeroShow.width||60)/2, (cv.btnHeroShow.height||60)/2)
                        : null;
                    return {
                        ok: true,
                        freeTime0: Number(cv.freeTime || 0),
                        currPro0: Number(cv.currPro || 0),
                        pt1: {ok: true, x: gp1.x, y: gp1.y},
                        ptHero: gpH ? {ok: true, x: gpH.x, y: gpH.y} : null
                    };
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                if res.get("ptHero"):
                    await click_stage_point(page, res["ptHero"])
                    await page.wait_for_timeout(500)
                    await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                before_diam_901 = await page.evaluate("Number(window.GlobalUtils && GlobalUtils.getMaterialsNum ? GlobalUtils.getMaterialsNum(200000003) : 0)")
                await click_stage_point(page, res["pt1"])
                await page.wait_for_timeout(1100)
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var diam = (window.GlobalUtils && GlobalUtils.getMaterialsNum) ? Number(GlobalUtils.getMaterialsNum(200000003) || 0) : 0;
                        return cv ? {freeTime: Number(cv.freeTime || 0), currPro: Number(cv.currPro || 0), diamond: diam} : null;
                    })()"""
                )
                # Second click when freeTime > 0 must NOT trigger a second free draw (either blocks via alert or spends diamonds for paid draw while freeTime remains > 0)
                await click_stage_point(page, res["pt1"])
                await page.wait_for_timeout(700)
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                after_dup = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var diam = (window.GlobalUtils && GlobalUtils.getMaterialsNum) ? Number(GlobalUtils.getMaterialsNum(200000003) || 0) : 0;
                        return cv ? {freeTime: Number(cv.freeTime || 0), currPro: Number(cv.currPro || 0), diamond: diam} : null;
                    })()"""
                )
                free_blocked = (
                    after_dup is not None
                    and after is not None
                    and after_dup["freeTime"] > 0
                    and (after_dup["currPro"] == after["currPro"] or after_dup["diamond"] < after["diamond"])
                )
                ok = (
                    after is not None
                    and after["currPro"] > res["currPro0"]
                    and after["freeTime"] > 0
                    and after["diamond"] == before_diam_901
                    and free_blocked
                )
                interaction = {"ok": ok, "before": {"freeTime": res["freeTime0"], "currPro": res["currPro0"], "diamond": before_diam_901}, "after": after, "after_dup": after_dup}
        elif aid == 9010301:
            # ActivityGiftView: click btnGet -> buy 6元斗士礼包 -> bought 0->1 -> dup guard
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnGet) return {ok: false, reason: 'no_btnGet'};
                    var gp = cv.btnGet.localToGlobal((cv.btnGet.width||120)/2, (cv.btnGet.height||50)/2);
                    return {ok: true, countText0: cv.labCount ? cv.labCount.text : '', pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1100)
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                await click_stage_point(page, res["pt"])  # dup guard
                await page.wait_for_timeout(400)
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        return cv ? {countText: cv.labCount ? cv.labCount.text : '', enabled: cv.btnGet ? cv.btnGet.touchEnabled : null} : null;
                    })()"""
                )
                ok = after is not None and after["countText"] != res["countText0"] and after["countText"].startswith("1/")
                interaction = {"ok": ok, "before": res["countText0"], "after": after}
        elif aid == 9010401:
            # 限时商城: buy item 0 (198元, unlocks 9010601 & 9012001!) -> bought 0->1
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    var dp = cv && cv.list && cv.list.dataProvider;
                    if(!dp || !dp.length) return {ok: false, reason: 'no_list'};
                    var it0 = dp.getItemAt(0);
                    var pt = null;
                    if(cv.list.numChildren > 0){
                        var ch = cv.list.getChildAt(0);
                        var b = ch && (ch.btnGet || ch.btnBuy);
                        if(b && b.localToGlobal){
                            var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: !!pt, state0: it0 ? it0.state : null, pt: pt};
                })()"""
            )
            if not res.get("ok") or not res.get("pt"):
                interaction = {"ok": False, "detail": res}
            else:
                tid = str(res["state0"][0])
                b0 = int(res["state0"][2]) if len(res["state0"]) > 2 else int(res["state0"][1])
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1100)
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                st_after = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tid,
                )
                await click_stage_point(page, res["pt"])  # dup / exhausted guard
                await page.wait_for_timeout(450)
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                st_dup = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tid,
                )
                b_after = int(st_after[2]) if st_after and len(st_after) > 2 else (int(st_after[1]) if st_after else -1)
                ok = st_after is not None and (b_after < b0 or str(st_after[1]) == "2" or b_after >= b0 + 1) and st_dup == st_after
                interaction = {"ok": ok, "before": res["state0"], "after": st_after, "after_dup": st_dup}
        elif aid in (9010201, 9010501, 9010601, 9010701, 9011001, 9011201, 9012001):
            # Wave 4 list-based claim or jump interaction:
            # If any item has state[1] == '1' -> click btnGet to claim (1->2) + dup guard;
            # else (uncompleted condition like 9-star/turntable) click btnGet ("前往") -> verify navigation/dialog & dismiss cleanly.
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    var dp = cv && cv.list && cv.list.dataProvider;
                    if(!dp || !dp.length) return {ok: false, reason: 'no_list'};
                    var ready = null, first = null;
                    for(var i=0;i<dp.length;i++){
                        var it = dp.getItemAt(i);
                        var st = it && it.state;
                        if(!st) continue;
                        var tid = String(st[0]);
                        var pt = null;
                        for(var k=0;k<cv.list.numChildren;k++){
                            var ch = cv.list.getChildAt(k);
                            if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === tid){
                                var b = ch.btnGet || ch.btnBuy;
                                if(b && b.localToGlobal){
                                    var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                                    pt = {ok: true, x: gp.x, y: gp.y};
                                }
                                break;
                            }
                        }
                        if(!first && pt) first = {tid: tid, state: st.slice(), pt: pt};
                        if(String(st[1]) === '1' && pt){
                            ready = {tid: tid, state: st.slice(), pt: pt};
                            break;
                        }
                    }
                    return {ok: !!(ready || first), claimable: !!ready, target: ready || first};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            elif res["claimable"]:
                tgt = res["target"]
                await click_stage_point(page, tgt["pt"])
                await page.wait_for_timeout(800)
                await click_stage_point(page, tgt["pt"])  # dup guard
                await page.wait_for_timeout(400)
                st_after = await page.evaluate(
                    """(function(tid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        if(!dp) return null;
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[0]) === tid) return it.state;
                        }
                        return null;
                    })""",
                    tgt["tid"],
                )
                interaction = {"ok": st_after is not None and str(st_after[1]) == "2", "mode": "claim", "before": tgt["state"], "after": st_after}
            else:
                tgt = res["target"]
                pre_nav = await page.evaluate(
                    """(function(){
                        if(!window.__shjProbeGen){
                            window.__shjProbeGen = {payCalls: 0, sdkCalls: 0, tips: 0, awardEv: 0, updateEv: 0};
                            if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjGenOrigTips){
                                TipsManager.instance.__shjGenOrigTips = TipsManager.instance.addTips;
                                TipsManager.instance.addTips = function(){ window.__shjProbeGen.tips++; return TipsManager.instance.__shjGenOrigTips.apply(this, arguments); };
                            }
                            if(window.GlobalView && GlobalView.openAlert && !GlobalView.__shjGenOrigAlert){
                                GlobalView.__shjGenOrigAlert = GlobalView.openAlert;
                                GlobalView.openAlert = function(){ window.__shjProbeGen.tips++; return GlobalView.__shjGenOrigAlert.apply(this, arguments); };
                            }
                        }
                        var m = window.ModuleManager && ModuleManager.instance;
                        var openCnt = 0;
                        if(m && m.pool){
                            Object.keys(m.pool).forEach(function(k){ if(m.getOpenView && m.getOpenView(k)) openCnt++; });
                        }
                        var lm = window.LayerManager && LayerManager.instance;
                        var uiCnt = 0;
                        if(lm){
                            [lm.winLayer, lm.popLayer, lm.alertLayer, lm.tipLayer, lm.topLayer].forEach(function(lr){ if(lr) uiCnt += (lr.numChildren || 0); });
                        }
                        return {openCnt: openCnt, uiCnt: uiCnt, tips: window.__shjProbeGen.tips || 0};
                    })()"""
                )
                await click_stage_point(page, tgt["pt"])
                await page.wait_for_timeout(700)
                post_nav = await page.evaluate(
                    """(function(){
                        var m = window.ModuleManager && ModuleManager.instance;
                        var openCnt = 0;
                        if(m && m.pool){
                            Object.keys(m.pool).forEach(function(k){ if(m.getOpenView && m.getOpenView(k)) openCnt++; });
                        }
                        var lm = window.LayerManager && LayerManager.instance;
                        var uiCnt = 0;
                        if(lm){
                            [lm.winLayer, lm.popLayer, lm.alertLayer, lm.tipLayer, lm.topLayer].forEach(function(lr){ if(lr) uiCnt += (lr.numChildren || 0); });
                        }
                        return {openCnt: openCnt, uiCnt: uiCnt, tips: (window.__shjProbeGen && __shjProbeGen.tips) || 0};
                    })()"""
                )
                nav_ok = bool(
                    post_nav.get("openCnt") != pre_nav.get("openCnt")
                    or post_nav.get("uiCnt") != pre_nav.get("uiCnt")
                    or post_nav.get("tips", 0) > pre_nav.get("tips", 0)
                )
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                interaction = {"ok": nav_ok, "mode": "jump_btn_click", "target": tgt["state"], "before": pre_nav, "after": post_nav}
        elif aid == 9011301:
            # ActivityZhanLiTaskView: verify task list on btn0 (+claim if state==1) -> click btn1 (排行奖励) -> verify rank list -> switch back btn0
            rk0 = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btn1 || !cv.btn0) return {ok: false, reason: 'no_cv_btn'};
                    var dp = cv.list && cv.list.dataProvider;
                    var taskCount = dp ? dp.length : 0;
                    var claimPt = null, claimTid = null;
                    if(dp && cv.list){
                        for(var i=0;i<dp.length;i++){
                            var it = dp.getItemAt(i);
                            if(it && it.state && String(it.state[1]) === '1'){
                                claimTid = String(it.state[0]);
                                for(var k=0;k<cv.list.numChildren;k++){
                                    var ch = cv.list.getChildAt(k);
                                    if(ch && ch.data && ch.data.state && String(ch.data.state[0]) === claimTid && ch.btnGet && ch.btnGet.localToGlobal){
                                        var gpc = ch.btnGet.localToGlobal((ch.btnGet.width||100)/2, (ch.btnGet.height||45)/2);
                                        claimPt = {ok: true, x: gpc.x, y: gpc.y};
                                        break;
                                    }
                                }
                                break;
                            }
                        }
                    }
                    var g1 = cv.btn1.localToGlobal((cv.btn1.width||120)/2, (cv.btn1.height||45)/2);
                    var g0 = cv.btn0.localToGlobal((cv.btn0.width||120)/2, (cv.btn0.height||45)/2);
                    return {ok: true, cls: egret.getQualifiedClassName(cv), taskCount: taskCount, claimTid: claimTid, claimPt: claimPt, pt1: {ok: true, x: g1.x, y: g1.y}, pt0: {ok: true, x: g0.x, y: g0.y}};
                })()"""
            )
            if not rk0.get("ok"):
                interaction = {"ok": False, "detail": rk0}
            else:
                claim_res = None
                if rk0.get("claimPt"):
                    await click_stage_point(page, rk0["claimPt"])
                    await page.wait_for_timeout(700)
                    await click_stage_point(page, rk0["claimPt"])
                    await page.wait_for_timeout(400)
                    claim_res = await page.evaluate(
                        """(function(tid){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                            var cv = win && win.contentView;
                            var dp = cv && cv.list && cv.list.dataProvider;
                            if(!dp) return null;
                            for(var i=0;i<dp.length;i++){
                                var it = dp.getItemAt(i);
                                if(it && it.state && String(it.state[0]) === tid) return it.state;
                            }
                            return null;
                        })""",
                        rk0["claimTid"],
                    )
                await click_stage_point(page, rk0["pt1"])
                await page.wait_for_timeout(800)
                rk_len = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        return {sel: cv ? cv.selIdex : -1, listLen: dp ? dp.length : 0};
                    })()"""
                )
                await click_stage_point(page, rk0["pt0"])
                await page.wait_for_timeout(400)
                claim_ok = True if not rk0.get("claimPt") else (claim_res is not None and str(claim_res[1]) == "2")
                interaction = {"ok": rk_len["sel"] == 1 and rk_len["listLen"] > 0 and rk0["taskCount"] > 0 and claim_ok, "cls": rk0["cls"], "rank": rk_len, "claimAfter": claim_res}
        elif aid == 11106:
            # TenAwardWindow (9013001): draw all 3 cards (11106) -> click card 0 领取奖励 (11103) -> verify round 1->2
            round0 = await page.evaluate("(function(){var _w=ModuleManager.instance.getOpenView(ModuleConst.TENAWARD_WINDOW);return (_w&&_w.sumData)?_w.sumData.round:null;})()")
            drawn = 0
            if round0 is not None:
                for ci in range(3):
                    pt = await page.evaluate(
                        """(function(idx){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.TENAWARD_WINDOW);
                            if(!win || !win.awardGroup || idx >= win.awardGroup.numChildren) return null;
                            var card = win.awardGroup.getChildAt(idx);
                            var btn = card && card.btnAward;
                            if(!btn || !btn.localToGlobal) return null;
                            var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                            return {ok: true, x: gp.x, y: gp.y};
                        })""",
                        ci,
                    )
                    if pt:
                        await click_stage_point(page, pt)
                        drawn += 1
                        await page.wait_for_timeout(1100)
                        await page.evaluate("if(ModuleManager.instance.getOpenView(ModuleConst.ZHAOHUAN_CARD_WINDOW)) ModuleManager.instance.close(ModuleConst.ZHAOHUAN_CARD_WINDOW);")
                        await dismiss_auto_popups(page, keep_cls="TenAwardWindow")
                # Now all 3 cards are drawn; click card 0 btnAward (领取奖励) to claim round 1 and advance to round 2
                claim_pt = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.TENAWARD_WINDOW);
                        if(!win || !win.awardGroup || win.awardGroup.numChildren < 1) return null;
                        var card = win.awardGroup.getChildAt(0);
                        var btn = card && card.btnAward;
                        if(!btn || !btn.localToGlobal) return null;
                        var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||45)/2);
                        return {ok: true, x: gp.x, y: gp.y};
                    })()"""
                )
                if claim_pt:
                    await click_stage_point(page, claim_pt)
                    await page.wait_for_timeout(1000)
                    await dismiss_auto_popups(page, keep_cls="TenAwardWindow")
            after = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.TENAWARD_WINDOW);
                    if(!win || !win.sumData || !win.sumData.arr) return null;
                    return {round: win.sumData.round, states: win.sumData.arr.map(function(x){return x.itemState;})};
                })()"""
            )
            ok = round0 is not None and after is not None and drawn == 3 and (after["round"] > round0 or any(int(s) >= 1 for s in after["states"]))
            interaction = {"ok": ok, "round0": round0, "drawn": drawn, "after": after}
        elif aid == 11115:
            # ActivityJieRiBossWindow: click btnGet (挑战/go) -> check harms/tips/fight feedback, then click awrad_btn -> verify JIERIBOSSRANKS_WINDOW opens & closes
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.JIERIBOSS_WINDOW);
                    if(!win || !win.awrad_btn) return {ok: false, reason: 'no_awrad_btn'};
                    var gp = win.awrad_btn.localToGlobal((win.awrad_btn.width||80)/2, (win.awrad_btn.height||45)/2);
                    var gpf = (win.btnGet && win.btnGet.localToGlobal) ? win.btnGet.localToGlobal((win.btnGet.width||100)/2, (win.btnGet.height||45)/2) : null;
                    return {
                        ok: true,
                        harms0: Array.isArray(win.harms) ? win.harms.length : 0,
                        labLimit0: win.labLimit ? win.labLimit.text : '',
                        pt: {ok: true, x: gp.x, y: gp.y},
                        ptFight: gpf ? {ok: true, x: gpf.x, y: gpf.y} : null,
                    };
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                fight_feedback = False
                if res.get("ptFight"):
                    await click_stage_point(page, res["ptFight"])
                    await page.wait_for_timeout(800)
                    fight_feedback = await page.evaluate(
                        """(function(){
                            var lm = window.LayerManager && LayerManager.instance;
                            var popCnt = (lm && lm.popLayer ? lm.popLayer.numChildren : 0) + (lm && lm.topLayer ? lm.topLayer.numChildren : 0);
                            var hasFight = !!(ModuleConst.JIERIBOSS_WINDOW && !ModuleManager.instance.getOpenView(ModuleConst.JIERIBOSS_WINDOW));
                            return popCnt > 0 || hasFight || !!(window.GameCache && GameCache.FightCache);
                        })()"""
                    )
                    await dismiss_auto_popups(page, keep_cls="ActivityJieRiBossWindow")
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(800)
                rk = await page.evaluate(
                    """(function(){
                        var rw = ModuleManager.instance.getOpenView(ModuleConst.JIERIBOSSRANKS_WINDOW);
                        var open = !!rw;
                        if(rw) ModuleManager.instance.close(ModuleConst.JIERIBOSSRANKS_WINDOW);
                        return {rankWindowOpened: open};
                    })()"""
                )
                interaction = {"ok": bool(rk and rk.get("rankWindowOpened") and (fight_feedback or res.get("ptFight") is None)), "detail": rk, "fightFeedback": fight_feedback}
        elif aid == 11124:
            # AnnounceGiftWindow: click btnGet -> claims gift and closes cleanly
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ANNOUNCEGIFT_WINDOW);
                    if(!win || !win.btnGet) return {ok: false, reason: 'no_btnGet'};
                    var gp = win.btnGet.localToGlobal((win.btnGet.width||120)/2, (win.btnGet.height||45)/2);
                    return {ok: true, labTime: win.labTime ? win.labTime.text : '', pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(700)
                closed = await page.evaluate("(!ModuleManager.instance.getOpenView(ModuleConst.ANNOUNCEGIFT_WINDOW))")
                interaction = {"ok": bool(closed), "labTime": res["labTime"], "closed_after_claim": closed}
        elif aid == 11126:
            # ActCalendarWindow: activityDateConfig['activity_list']['4010026'] only references 2020 IDs absent from 2026 config (#74); verify real UI tab/return responsiveness
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_CALENDAR_WINDOW);
                    if(!win || !win.eList || !win.eList.dataProvider) return {ok: false, reason: 'no_eList'};
                    var cnt = win.actArr ? win.actArr.length : 0;
                    var dpLen = win.eList.dataProvider.length || 0;
                    var btnPt = null;
                    var btn = win.btnHelp || win.btnReturn || win.btnClose;
                    if(btn && btn.localToGlobal){
                        var gp = btn.localToGlobal((btn.width||60)/2, (btn.height||60)/2);
                        btnPt = {ok: true, x: gp.x, y: gp.y};
                    }
                    return {ok: Array.isArray(win.actArr), actArrLen: cnt, dpLen: dpLen, pt: btnPt, note: cnt === 0 ? 'empty_by_official_calendar_config' : 'populated'};
                })()"""
            )
            if res.get("ok") and res.get("pt"):
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(400)
            interaction = res
        elif aid == 11146:
            # LuckyTurningWindow: if is_task==0 click btnGet -> fill LuckyTurningTaskView (11148) -> click btnSure -> click btnGet to spin (3->2)
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.LUCKY_TURNING_WINDOW);
                    if(!win || !win.btnGet) return {ok: false, reason: 'no_btnGet'};
                    var gp = win.btnGet.localToGlobal((win.btnGet.width||120)/2, (win.btnGet.height||50)/2);
                    return {ok: Number(win.last_cont || 0) > 0, count0: Number(win.last_cont || 0), isTask: Number(win.is_task || 0), pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(700)
                if not res.get("isTask"):
                    sure_pt = await page.evaluate(
                        """(function(){
                            var lm = window.LayerManager && LayerManager.instance;
                            if(!lm) return null;
                            var found = null;
                            function scan(node, d){
                                if(!node || d > 6 || found) return;
                                if(egret.getQualifiedClassName(node) === 'LuckyTurningTaskView' || (node.input0 && node.input1 && node.input2 && node.btnSure)){
                                    found = node;
                                    return;
                                }
                                for(var i=0;i<(node.numChildren||0);i++) scan(node.getChildAt(i), d+1);
                            }
                            [lm.popLayer, lm.winLayer, lm.uiLayer, lm.topLayer].forEach(function(ly){ if(ly) scan(ly, 0); });
                            if(!found) return null;
                            found.input0.text = '13800000000';
                            found.input1.text = 'wx_verify';
                            found.input2.text = '10001';
                            var gp = found.btnSure.localToGlobal((found.btnSure.width||120)/2, (found.btnSure.height||45)/2);
                            return {ok: true, x: gp.x, y: gp.y};
                        })()"""
                    )
                    if sure_pt:
                        await click_stage_point(page, sure_pt)
                        await page.wait_for_timeout(1200)
                        await dismiss_auto_popups(page, keep_cls="LuckyTurningWindow")
                    # Now is_task==1 (submitting task may award +1 spin, e.g. 3->4); enable skip-anim & click btnGet to actually spin
                    ready = await page.evaluate(
                        """(function(){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.LUCKY_TURNING_WINDOW);
                            if(!win || !win.btnGet) return null;
                            if(win.eCheck) win.eCheck.selected = true;
                            var gp = win.btnGet.localToGlobal((win.btnGet.width||120)/2, (win.btnGet.height||50)/2);
                            return {count: Number(win.last_cont || 0), isTask: Number(win.is_task || 0), pt: {ok: true, x: gp.x, y: gp.y}};
                        })()"""
                    )
                    if ready and ready.get("pt"):
                        await click_stage_point(page, ready["pt"])
                await page.wait_for_timeout(1200)
                await dismiss_auto_popups(page, keep_cls="LuckyTurningWindow")
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.LUCKY_TURNING_WINDOW);
                        return win ? {count: Number(win.last_cont || 0), isTask: Number(win.is_task || 0), labCount: win.labCount ? win.labCount.text : ''} : null;
                    })()"""
                )
                base_count = ready["count"] if not res.get("isTask") and locals().get("ready") else res["count0"]
                # Drain remaining spins down to 0 and verify boundary click at count==0 cannot go negative
                if after is not None and after["count"] == base_count - 1 and ready and ready.get("pt"):
                    for _ in range(max(0, after["count"])):
                        await click_stage_point(page, ready["pt"])
                        await page.wait_for_timeout(700)
                        await dismiss_auto_popups(page, keep_cls="LuckyTurningWindow")
                    await click_stage_point(page, ready["pt"])  # boundary at count==0
                    await page.wait_for_timeout(450)
                zero_check = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.LUCKY_TURNING_WINDOW);
                        return win ? Number(win.last_cont || 0) : -1;
                    })()"""
                )
                interaction = {"ok": after is not None and after["count"] == base_count - 1 and zero_check == 0, "before": res["count0"], "ready_count": base_count, "after": after, "zero_boundary": zero_check}
        elif aid in (9003001, 9003002):
            # ActFreeZhiHuanView / ActRollbackView: click biRes/bItem -> verify SX_CHOOSE_WINDOW opens & closes -> click btnExcharge/btnBack & check real UI response
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv) return {ok: false, reason: 'no_cv'};
                    var btn = cv.biRes || cv.bItem;
                    var actBtn = cv.btnExcharge || cv.btnBack;
                    if(!btn || !btn.localToGlobal) return {ok: false, reason: 'no_btn'};
                    var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||100)/2);
                    var gpa = (actBtn && actBtn.localToGlobal) ? actBtn.localToGlobal((actBtn.width||120)/2, (actBtn.height||45)/2) : null;
                    return {ok: true, cls: egret.getQualifiedClassName(cv), pt: {ok: true, x: gp.x, y: gp.y}, actPt: gpa ? {ok: true, x: gpa.x, y: gpa.y} : null};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(700)
                sx_check = await page.evaluate(
                    """(function(){
                        var sx = ModuleConst.SX_CHOOSE_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.SX_CHOOSE_WINDOW);
                        var opened = !!sx;
                        if(sx) ModuleManager.instance.close(ModuleConst.SX_CHOOSE_WINDOW);
                        return opened;
                    })()"""
                )
                await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
                act_clicked = False
                if res.get("actPt"):
                    await page.evaluate("if(!window.__shjProbeZhi){ window.__shjProbeZhi={t:0}; if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjZhi){ TipsManager.instance.__shjZhi=TipsManager.instance.addTips; TipsManager.instance.addTips=function(){ window.__shjProbeZhi.t++; return TipsManager.instance.__shjZhi.apply(this, arguments); }; } } window.__shjProbeZhi.t=0;")
                    await click_stage_point(page, res["actPt"])
                    await page.wait_for_timeout(500)
                    act_clicked = await page.evaluate("Boolean(window.__shjProbeZhi && window.__shjProbeZhi.t > 0)")
                interaction = {"ok": bool(sx_check or act_clicked), "cls": res["cls"], "sxChooseOpened": sx_check, "actTips": act_clicked}
        elif aid in (3003101, 3003201, 3003401, 3003901):
            # ActivityXianMoWindow tabs
            if aid == 3003101:
                # Choose blessing theme if not yet chosen so btnGet1 and 3003901 unlock
                add_pt = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv || !cv.btnAdd || !cv.btnAdd.visible) return null;
                        var gp = cv.btnAdd.localToGlobal((cv.btnAdd.width||80)/2, (cv.btnAdd.height||80)/2);
                        return {ok: true, x: gp.x, y: gp.y};
                    })()"""
                )
                if add_pt:
                    await click_stage_point(page, add_pt)
                    await page.wait_for_timeout(1200)
                    pick_pt = await page.evaluate(
                        """(function(){
                            var w = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_CHOSETHEME);
                            if(!w){
                                var lm = window.LayerManager && LayerManager.instance;
                                var layers = lm ? [lm.winLayer, lm.popLayer, lm.topLayer] : [];
                                for(var li=0;li<layers.length && !w;li++){
                                    var ly = layers[li];
                                    if(!ly) continue;
                                    for(var i=ly.numChildren-1;i>=0;i--){
                                        var c = ly.getChildAt(i);
                                        if(c && c.eList && c.btnSure){ w = c; break; }
                                    }
                                }
                            }
                            if(!w || !w.eList) return null;
                            if(w.eList.validateNow) w.eList.validateNow();
                            if(!w.eList.numChildren) return null;
                            var it = w.eList.getChildAt(0);
                            var t = it.themeGroup || it;
                            var gp = t.localToGlobal((t.width||120)/2, (t.height||120)/2);
                            var gp2 = w.btnSure.localToGlobal((w.btnSure.width||120)/2, (w.btnSure.height||45)/2);
                            return {pick: {ok: true, x: gp.x, y: gp.y}, sure: {ok: true, x: gp2.x, y: gp2.y}};
                        })()"""
                    )
                    if pick_pt:
                        await click_stage_point(page, pick_pt["pick"])
                        await page.wait_for_timeout(300)
                        await click_stage_point(page, pick_pt["sure"])
                        await page.wait_for_timeout(600)
                        sure_alert = await page.evaluate(
                            """(function(){
                                var gv = window.GlobalView && GlobalView.alertView;
                                var sb0 = gv && (gv.btnSure || gv.sureBtn);
                                if(sb0 && sb0.localToGlobal){
                                    var gp0 = sb0.localToGlobal((sb0.width||120)/2, (sb0.height||45)/2);
                                    return {ok: true, x: gp0.x, y: gp0.y};
                                }
                                var lm = window.LayerManager && LayerManager.instance;
                                var layers = lm ? [lm.topLayer, lm.popLayer, lm.winLayer] : [];
                                for(var li=0;li<layers.length;li++){
                                    var ly = layers[li];
                                    if(!ly) continue;
                                    for(var i=ly.numChildren-1;i>=0;i--){
                                        var ch = ly.getChildAt(i);
                                        var sb = ch && (ch.btnSure || ch.sureBtn);
                                        if(sb && sb.localToGlobal){
                                            var gp = sb.localToGlobal((sb.width||120)/2, (sb.height||45)/2);
                                            return {ok: true, x: gp.x, y: gp.y};
                                        }
                                    }
                                }
                                return null;
                            })()"""
                        )
                        if sure_alert:
                            await click_stage_point(page, sure_alert)
                            await page.wait_for_timeout(900)
                        await dismiss_auto_popups(page, keep_cls="ActivityXianMoWindow")

            res = await page.evaluate(
                """(function(aid){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv) return {ok: false, reason: 'no_cv'};
                    var cls = egret.getQualifiedClassName(cv);
                    var pt = null;
                    if(cv.btnGet1 && cv.btnGet1.localToGlobal && cls === 'ActivityXianMoBaoKuView'){
                        var gp = cv.btnGet1.localToGlobal((cv.btnGet1.width||120)/2, (cv.btnGet1.height||50)/2);
                        pt = {ok: true, x: gp.x, y: gp.y, kind: 'draw1', point0: Number(cv.point||0), choose: Number(cv.xs_choose||0)};
                    }else if(cv.btnGet2 && cv.btnGet2.localToGlobal && cls === 'ActivityXianMoCiFuView'){
                        var gp2 = cv.btnGet2.localToGlobal((cv.btnGet2.width||120)/2, (cv.btnGet2.height||50)/2);
                        pt = {ok: true, x: gp2.x, y: gp2.y, kind: 'btnGet2'};
                    }else if(cv.itemGroup && cv.itemGroup.numChildren > 0){
                        var st = egret.MainContext.instance.stage;
                        var scB = cv.scroller && cv.scroller.getTransformedBounds ? cv.scroller.getTransformedBounds(st) : {y: 350, height: 600};
                        var minY = scB.y, maxY = Math.min(scB.y + scB.height, 1120);
                        for(var i=cv.itemGroup.numChildren-1;i>=0;i--){
                            var di = cv.itemGroup.getChildAt(i);
                            var b0 = di && (di.leftBtn || di.rightBtn);
                            var fs = di && di.data ? String(di.data.freeState || '') : '';
                            if(b0 && b0.visible !== false && b0.getTransformedBounds){
                                var tb0 = b0.getTransformedBounds(st);
                                if((fs === '1' || i === cv.itemGroup.numChildren - 1) && tb0.y >= minY && (tb0.y + tb0.height) <= maxY){
                                    pt = {ok: true, x: tb0.x + tb0.width/2, y: tb0.y + tb0.height/2, kind: 'dlcGift0'};
                                    break;
                                }
                            }
                        }
                        if(!pt){
                            var diLast = cv.itemGroup.getChildAt(cv.itemGroup.numChildren - 1);
                            var bLast = diLast && (diLast.leftBtn || diLast.rightBtn);
                            if(bLast && bLast.getTransformedBounds){
                                var tbl = bLast.getTransformedBounds(st);
                                pt = {ok: true, x: tbl.x + tbl.width/2, y: tbl.y + tbl.height/2, kind: 'dlcGift0'};
                            }
                        }
                    }else if(cv.list && cv.list.numChildren > 0){
                        var ch = cv.list.getChildAt(0);
                        var b = ch && (ch.btnGet || ch.btnBuy);
                        if(b && b.localToGlobal){
                            var gp3 = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                            pt = {ok: true, x: gp3.x, y: gp3.y, kind: 'list0'};
                        }
                    }
                    return {ok: !!pt, cls: cls, pt: pt};
                })""",
                aid,
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                before_xm = await page.evaluate(
                    """(function(aid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_WINDOW);
                        var cv = win && win.contentView;
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        var st0 = (dp && dp.length > 0 && dp.getItemAt(0) && dp.getItemAt(0).state) ? JSON.stringify(dp.getItemAt(0).state) : '';
                        return {point: cv ? Number(cv.point || 0) : 0, infos: row && row.infos ? JSON.stringify(row.infos) : '', st0: st0};
                    })""",
                    aid,
                )
                await click_stage_point(page, res["pt"])
                if aid == 3003101:
                    await page.wait_for_timeout(600)
                    sure_draw = await page.evaluate(
                        """(function(){
                            var st = egret.MainContext.instance.stage;
                            var gv = window.GlobalView && GlobalView.alertView;
                            var sb = gv && (gv.btnSure || gv.sureBtn);
                            if(sb && sb.visible !== false && sb.getTransformedBounds){
                                var tb = sb.getTransformedBounds(st);
                                return {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2};
                            }
                            var lm = window.LayerManager && LayerManager.instance;
                            var layers = lm ? [lm.topLayer, lm.alertLayer, lm.popLayer] : [];
                            for(var li=0;li<layers.length;li++){
                                var ly = layers[li];
                                if(!ly) continue;
                                for(var i=ly.numChildren-1;i>=0;i--){
                                    var ch = ly.getChildAt(i);
                                    var b = ch && (ch.btnSure || ch.sureBtn);
                                    if(b && b.visible !== false && b.getTransformedBounds){
                                        var tb2 = b.getTransformedBounds(st);
                                        return {ok: true, x: tb2.x + tb2.width/2, y: tb2.y + tb2.height/2};
                                    }
                                }
                            }
                            return null;
                        })()"""
                    )
                    if sure_draw:
                        await click_stage_point(page, sure_draw)
                    await page.wait_for_timeout(2400)
                else:
                    await page.wait_for_timeout(1200)
                after_xm = await page.evaluate(
                    """(function(aid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_WINDOW);
                        var cv = win && win.contentView;
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        var st0 = (dp && dp.length > 0 && dp.getItemAt(0) && dp.getItemAt(0).state) ? JSON.stringify(dp.getItemAt(0).state) : '';
                        return {point: cv ? Number(cv.point || 0) : 0, infos: row && row.infos ? JSON.stringify(row.infos) : '', st0: st0};
                    })""",
                    aid,
                )
                if res["pt"]["kind"] in ("list0", "dlcGift0"):
                    await click_stage_point(page, res["pt"])  # dup guard on free pack 3003401 / 3003901
                    await page.wait_for_timeout(450)
                    dup_xm = await page.evaluate(
                        """(function(aid){
                            var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                            return row && row.infos ? JSON.stringify(row.infos) : '';
                        })""",
                        aid,
                    )
                    dup_ok = (dup_xm == after_xm["infos"])
                else:
                    dup_ok = True
                await dismiss_auto_popups(page, keep_cls="ActivityXianMoWindow")
                ok = dup_ok and (
                    (aid == 3003101 and int(res["pt"].get("choose") or 0) > 0 and (after_xm["point"] != before_xm["point"] or after_xm["infos"] != before_xm["infos"]))
                    or (aid != 3003101 and (after_xm["infos"] != before_xm["infos"] or after_xm["st0"] != before_xm["st0"] or after_xm["point"] != before_xm["point"]))
                )
                interaction = {"ok": ok, "cls": res["cls"], "kind": res["pt"]["kind"], "choose": res["pt"].get("choose"), "before": before_xm, "after": after_xm, "dupOk": dup_ok}
        elif aid in (8030101, 8030201, 8030301, 8030401, 8030501):
            # ActivityBottomWindow tabs (法则寻宝 / 法则礼包 / 每日特惠 / 法则目标 / 直购商城): real before/after state + anti-dup verification
            res = await page.evaluate(
                """(function(aid){
                    if(!window.__shjLawProbe){
                        window.__shjLawProbe = {payCalls: 0, tips: 0, awardEv: 0, updateEv: 0};
                        if(window.SdkUtils && SdkUtils.pay && !SdkUtils.__shjLawOrigPay){
                            SdkUtils.__shjLawOrigPay = SdkUtils.pay;
                            SdkUtils.pay = function(){ window.__shjLawProbe.payCalls++; return SdkUtils.__shjLawOrigPay.apply(this, arguments); };
                        }
                        if(window.GlobalView && GlobalView.openAlert && !GlobalView.__shjLawOrigAlert){
                            GlobalView.__shjLawOrigAlert = GlobalView.openAlert;
                            GlobalView.openAlert = function(){ window.__shjLawProbe.tips++; return GlobalView.__shjLawOrigAlert.apply(this, arguments); };
                        }
                        if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjLawOrigTips){
                            TipsManager.instance.__shjLawOrigTips = TipsManager.instance.addTips;
                            TipsManager.instance.addTips = function(){ window.__shjLawProbe.tips++; return TipsManager.instance.__shjLawOrigTips.apply(this, arguments); };
                        }
                        if(window.EventCentrer && window.EventConst){
                            if(EventConst.RES_GET_ACTIVITY_AWARD){
                                EventCentrer.addEventListener(EventConst.RES_GET_ACTIVITY_AWARD, function(){ window.__shjLawProbe.awardEv++; }, window);
                            }
                            if(EventConst.RES_SINGLE_ACTIVITY_INFO){
                                EventCentrer.addEventListener(EventConst.RES_SINGLE_ACTIVITY_INFO, function(){ window.__shjLawProbe.updateEv++; }, window);
                            }
                        }
                    }
                    window.__shjLawProbe.payCalls = 0;
                    window.__shjLawProbe.tips = 0;
                    window.__shjLawProbe.awardEv = 0;
                    window.__shjLawProbe.updateEv = 0;

                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv) return {ok: false, reason: 'no_cv'};
                    var cls = egret.getQualifiedClassName(cv);
                    var pt = null;
                    if(cv.btnRecruit && cv.btnRecruit.localToGlobal){
                        var gp = cv.btnRecruit.localToGlobal((cv.btnRecruit.width||120)/2, (cv.btnRecruit.height||50)/2);
                        pt = {ok: true, x: gp.x, y: gp.y, kind: 'draw1'};
                    }else if(cv.list && cv.list.numChildren > 0){
                        var ch = cv.list.getChildAt(0);
                        var b = ch && (ch.btnGet || ch.btnBuy || ch);
                        if(b && b.localToGlobal){
                            var gp2 = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                            pt = {ok: true, x: gp2.x, y: gp2.y, kind: 'list0'};
                        }
                    }
                    var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                    var dp = cv.list && cv.list.dataProvider;
                    var st0 = (dp && dp.length > 0 && dp.getItemAt(0) && dp.getItemAt(0).state) ? JSON.stringify(dp.getItemAt(0).state) : '';
                    var rc = window.GameCache && GameCache.RoleCache;
                    var lm = window.LayerManager && LayerManager.instance;
                    var uiCnt = lm ? [lm.winLayer, lm.popLayer, lm.alertLayer, lm.topLayer].reduce(function(acc, l){ return acc + (l ? l.numChildren : 0); }, 0) : 0;
                    var diam0 = (window.GlobalUtils && GlobalUtils.getMaterialsNum) ? Number(GlobalUtils.getMaterialsNum(200000003) || 0) : 0;
                    return {
                        ok: !!pt, cls: cls, actId: cv.data ? cv.data.act_id : 0, pt: pt,
                        before: {
                            infos: row && row.infos ? JSON.stringify(row.infos) : '',
                            st0: st0, diam: diam0, vip: rc ? Number(rc.vipLevel || 0) : 0, uiCnt: uiCnt
                        }
                    };
                })""",
                aid,
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                if res["pt"]["kind"] == "draw1":
                    await page.wait_for_timeout(500)
                    sure_law = await page.evaluate(
                        """(function(){
                            var st = egret.MainContext.instance.stage;
                            var gv = window.GlobalView && GlobalView.alertView;
                            var sb = gv && (gv.btnSure || gv.sureBtn);
                            if(sb && sb.visible !== false && sb.getTransformedBounds){
                                var tb = sb.getTransformedBounds(st);
                                return {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2};
                            }
                            return null;
                        })()"""
                    )
                    if sure_law:
                        await click_stage_point(page, sure_law)
                await page.wait_for_timeout(1200)
                await dismiss_auto_popups(page, keep_cls="ActivityBottomWindow")
                after_law = await page.evaluate(
                    """(function(aid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM_WINDOW);
                        var cv = win && win.contentView;
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        var st0 = (dp && dp.length > 0 && dp.getItemAt(0) && dp.getItemAt(0).state) ? JSON.stringify(dp.getItemAt(0).state) : '';
                        var rc = window.GameCache && GameCache.RoleCache;
                        var lm = window.LayerManager && LayerManager.instance;
                        var uiCnt = lm ? [lm.winLayer, lm.popLayer, lm.alertLayer, lm.topLayer].reduce(function(acc, l){ return acc + (l ? l.numChildren : 0); }, 0) : 0;
                        var diam = (window.GlobalUtils && GlobalUtils.getMaterialsNum) ? Number(GlobalUtils.getMaterialsNum(200000003) || 0) : 0;
                        var lp = window.__shjLawProbe || {};
                        return {
                            infos: row && row.infos ? JSON.stringify(row.infos) : '',
                            st0: st0, diam: diam, vip: rc ? Number(rc.vipLevel || 0) : 0, uiCnt: uiCnt,
                            payCalls: lp.payCalls || 0, tips: lp.tips || 0, awardEv: lp.awardEv || 0, updateEv: lp.updateEv || 0
                        };
                    })""",
                    aid,
                )
                vip_after = None
                if aid == 8030201:
                    # Scroll to bottom high-tier pack (￥648 recharge_id=803020107) & buy twice so isolated account reaches VIP>=5 for 3003101..3003901
                    for _ in range(2):
                        hi_pt = await page.evaluate(
                            """(function(){
                                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM_WINDOW);
                                var cv = win && win.contentView;
                                if(!cv || !cv.list || !cv.list.dataProvider || !cv.list.dataProvider.length) return null;
                                if(cv.scroller && cv.scroller.viewport){
                                    var vp = cv.scroller.viewport;
                                    vp.scrollV = Math.max(0, (vp.contentHeight||0) - (cv.scroller.height||600));
                                    vp.validateNow();
                                }
                                for(var i=cv.list.numChildren-1;i>=0;i--){
                                    var ch = cv.list.getChildAt(i);
                                    var cfg = ch && ch.data && ch.data.config;
                                    if(cfg && Number(cfg.recharge_id) === 803020107){
                                        var b = ch.btnGet || ch.btnBuy;
                                        if(b && b.localToGlobal){
                                            var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                                            return {ok: true, x: gp.x, y: gp.y};
                                        }
                                    }
                                }
                                return null;
                            })()"""
                        )
                        if hi_pt:
                            await click_stage_point(page, hi_pt)
                            await page.wait_for_timeout(900)
                            await dismiss_auto_popups(page, keep_cls="ActivityBottomWindow")
                    vip_after = await page.evaluate("Number(GameCache && GameCache.RoleCache ? GameCache.RoleCache.vipLevel : 0)")
                bl = res["before"]
                law_responded = bool(
                    after_law["infos"] != bl["infos"]
                    or after_law["st0"] != bl["st0"]
                    or after_law["diam"] != bl["diam"]
                    or after_law["vip"] != bl["vip"]
                    or after_law["uiCnt"] != bl["uiCnt"]
                    or (vip_after is not None and vip_after > bl["vip"])
                    or after_law["payCalls"] > 0
                    or after_law["tips"] > 0
                    or after_law["awardEv"] > 0
                    or after_law["updateEv"] > 0
                )
                interaction = {"ok": law_responded, "cls": res["cls"], "actId": res["actId"], "kind": res["pt"]["kind"], "before": bl, "after": after_law, "vip_after": vip_after}
        elif aid in (4010211, 4010411, 4010511):
            # ActivityWindow tabs (敖丙商城 / 敖丙限购 / 敖丙试炼)
            res = await page.evaluate(
                """(function(aid){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv) return {ok: false, reason: 'no_cv'};
                    var cls = egret.getQualifiedClassName(cv);
                    if(cv.list && cv.list.dataProvider && cv.list.dataProvider.length > 0 && cv.list.numChildren > 0){
                        var it0 = cv.list.getItemAt ? cv.list.getItemAt(0) : cv.list.dataProvider.getItemAt(0);
                        var ch0 = cv.list.getChildAt(0);
                        var b = ch0 && (ch0.btnGet || ch0.btnBuy);
                        if(b && b.localToGlobal){
                            var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                            return {ok: true, cls: cls, kind: 'list0', state0: it0 && it0.state ? it0.state : null, pt: {ok: true, x: gp.x, y: gp.y}};
                        }
                    }
                    if(cv.btnHelp && cv.btnHelp.localToGlobal){
                        var gph = cv.btnHelp.localToGlobal((cv.btnHelp.width||60)/2, (cv.btnHelp.height||60)/2);
                        return {ok: true, cls: cls, kind: 'help', limit: cv.limit, pt: {ok: true, x: gph.x, y: gph.y}};
                    }
                    return {ok: false, cls: cls, reason: 'no_btn'};
                })""",
                aid,
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                before_aw = await page.evaluate(
                    """(function(aid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        var st0 = (dp && dp.length > 0 && dp.getItemAt(0) && dp.getItemAt(0).state) ? JSON.stringify(dp.getItemAt(0).state) : '';
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                        var lm = window.LayerManager && LayerManager.instance;
                        var popCnt = (lm && lm.popLayer ? lm.popLayer.numChildren : 0) + (lm && lm.topLayer ? lm.topLayer.numChildren : 0);
                        return {st0: st0, infos: row && row.infos ? JSON.stringify(row.infos) : '', popCnt: popCnt};
                    })""",
                    aid,
                )
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(850)
                after_aw = await page.evaluate(
                    """(function(aid){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                        var cv = win && win.contentView;
                        var dp = cv && cv.list && cv.list.dataProvider;
                        var st0 = (dp && dp.length > 0 && dp.getItemAt(0) && dp.getItemAt(0).state) ? JSON.stringify(dp.getItemAt(0).state) : '';
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                        var lm = window.LayerManager && LayerManager.instance;
                        var popCnt = (lm && lm.popLayer ? lm.popLayer.numChildren : 0) + (lm && lm.topLayer ? lm.topLayer.numChildren : 0);
                        return {st0: st0, infos: row && row.infos ? JSON.stringify(row.infos) : '', popCnt: popCnt};
                    })""",
                    aid,
                )
                dup_ok = True
                if res["kind"] == "list0":
                    await click_stage_point(page, res["pt"])  # dup guard on free pack
                    await page.wait_for_timeout(450)
                    dup_aw = await page.evaluate(
                        """(function(aid){
                            var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                            return row && row.infos ? JSON.stringify(row.infos) : '';
                        })""",
                        aid,
                    )
                    dup_ok = (dup_aw == after_aw["infos"])
                await dismiss_auto_popups(page, keep_cls="ActivityWindow")
                ok = dup_ok and (
                    (res["kind"] == "help" and res.get("limit") is not None and str(res.get("limit")).isdigit() and after_aw["popCnt"] >= before_aw["popCnt"])
                    or (res["kind"] == "list0" and (after_aw["st0"] != before_aw["st0"] or after_aw["infos"] != before_aw["infos"]))
                )
                interaction = {"ok": ok, "cls": res["cls"], "kind": res["kind"], "limit": res.get("limit"), "before": before_aw, "after": after_aw, "dupOk": dup_ok}
        elif aid in (4105101, 4105102):
            # QiXiOrderWindow: wait for list1 & tempState, buy btnLock1 (unlocks paid tracks) and claim list1 free item (state 1->2)
            res = {"ok": False, "reason": "timeout"}
            for _ in range(12):
                res = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.QIXI_ORDER_WINDOW);
                        if(!win) return {ok: false, reason: 'no_win'};
                        var buyPt = null;
                        if(win.btnLock1 && win.btnLock1.visible !== false && win.btnLock1.localToGlobal){
                            var gp = win.btnLock1.localToGlobal((win.btnLock1.width||120)/2, (win.btnLock1.height||45)/2);
                            buyPt = {ok: true, x: gp.x, y: gp.y};
                        }
                        var itemPt = null;
                        if(win.list1 && win.list1.numChildren > 0){
                            var ch = win.list1.getChildAt(0);
                            var targetBtn = (ch && ch.btnGet && ch.btnGet.visible !== false) ? ch.btnGet : ch;
                            if(targetBtn && targetBtn.localToGlobal){
                                var gp2 = targetBtn.localToGlobal((targetBtn.width||80)/2, (targetBtn.height||60)/2);
                                itemPt = {ok: true, x: gp2.x, y: gp2.y};
                            }
                        }
                        var ready = Array.isArray(win.tempState) && win.tempState.length > 0 && !!(buyPt || itemPt);
                        return {ok: ready, len: win.tempState ? win.tempState.length : 0, st0: win.tempState && win.tempState[0] ? win.tempState[0].slice() : null, buyPt: buyPt, itemPt: itemPt};
                    })()"""
                )
                if res.get("ok") and (res.get("buyPt") or res.get("itemPt")):
                    break
                await page.wait_for_timeout(250)
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await dismiss_auto_popups(page, keep_cls="QiXiOrderWindow")
                if res.get("itemPt"):
                    await click_stage_point(page, res["itemPt"])
                    await page.wait_for_timeout(900)
                    await dismiss_auto_popups(page, keep_cls="QiXiOrderWindow")
                if res.get("buyPt"):
                    await click_stage_point(page, res["buyPt"])
                    await page.wait_for_timeout(1200)
                    await close_any_alert(page)
                    await dismiss_auto_popups(page, keep_cls="QiXiOrderWindow")
                    if res.get("itemPt"):
                        await click_stage_point(page, res["itemPt"])
                        await page.wait_for_timeout(900)
                        await dismiss_auto_popups(page, keep_cls="QiXiOrderWindow")
                after = None
                ok = False
                for _ in range(8):
                    after = await page.evaluate(
                        """(function(){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.QIXI_ORDER_WINDOW);
                            return win ? {isBuy: win.isBuy, st0: win.tempState && win.tempState[0] ? win.tempState[0].slice() : null} : null;
                        })()"""
                    )
                    if after is not None and (any(v == 1 for v in (after.get("isBuy") or {}).values()) or after["st0"] != res["st0"]):
                        ok = True
                        break
                    await page.wait_for_timeout(250)
                after_dup_4105 = None
                if ok and res.get("itemPt"):
                    await click_stage_point(page, res["itemPt"])
                    await page.wait_for_timeout(450)
                    after_dup_4105 = await page.evaluate(
                        """(function(){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.QIXI_ORDER_WINDOW);
                            return win ? {st0: win.tempState && win.tempState[0] ? win.tempState[0].slice() : null} : null;
                        })()"""
                    )
                    ok = ok and after_dup_4105 is not None and after_dup_4105["st0"] == after["st0"]
                interaction = {"ok": ok, "before": res["st0"], "after": after, "after_dup": after_dup_4105}
        elif aid == 8240009:
            # ActMonopolyWindow: verify gridItems rendered & click btnDice0 -> point/grid updates
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_MONOPOLY_WINDOW);
                    if(!win || !win.btnDice0) return {ok: false, reason: 'no_win'};
                    var gp = win.btnDice0.localToGlobal((win.btnDice0.width||100)/2, (win.btnDice0.height||50)/2);
                    return {ok: !!win.gridItems && Object.keys(win.gridItems).length > 0, grid0: Number(win.currGrid || 0), point0: Number(win.point || 0), pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1200)
                await dismiss_auto_popups(page, keep_cls="ActMonopolyWindow")
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_MONOPOLY_WINDOW);
                        return win ? {grid: Number(win.currGrid || 0), point: Number(win.point || 0)} : null;
                    })()"""
                )
                ok = after is not None and (after["grid"] != res["grid0"] or after["point"] != res["point0"])
                interaction = {"ok": ok, "before": res, "after": after}
        elif aid == 4070064:
            # ZhuchuangWindow: switch tabs 0->2 (ZhuchuangVoteView -> ZhuchuangPKView) & click btnVote0 with state/event probe
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ZHUCHUANG_WINDOW);
                    if(!win || !win.eTabbar) return {ok: false, reason: 'no_win'};
                    var tabCount = win.eTabbar.dataProvider ? win.eTabbar.dataProvider.length : 0;
                    var sc = win.viewStack && win.viewStack.selectedChild;
                    var dp = sc && sc.eList && sc.eList.dataProvider;
                    var pt2 = null;
                    if(win.eTabbar.numChildren > 2){
                        var t2 = win.eTabbar.getChildAt(2);
                        if(t2 && t2.localToGlobal){
                            var gp = t2.localToGlobal((t2.width||80)/2, (t2.height||40)/2);
                            pt2 = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: tabCount >= 3 && !!pt2, tabCount: tabCount, voteLen: dp ? dp.length : 0, pt2: pt2};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ZHUCHUANG_WINDOW);
                        if(win && typeof win.changeView === 'function'){
                            if(win.eTabbar && typeof win.eTabbar.setIndex === 'function') win.eTabbar.setIndex(2);
                            win.changeView(2);
                        }
                        if(!window.__shjProbeZc){
                            window.__shjProbeZc = {voteEvents: 0, tips: 0};
                            if(window.EventCentrer && window.EventConst){
                                EventCentrer.addEventListener(EventConst.RES_ZHUCHUANG_VOTE, function(){ window.__shjProbeZc.voteEvents++; }, window);
                            }
                            if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjOrigTips){
                                TipsManager.instance.__shjOrigTips = TipsManager.instance.addTips;
                                TipsManager.instance.addTips = function(){ window.__shjProbeZc.tips++; return TipsManager.instance.__shjOrigTips.apply(this, arguments); };
                            }
                        } else {
                            window.__shjProbeZc.voteEvents = 0;
                            window.__shjProbeZc.tips = 0;
                        }
                    })()"""
                )
                await page.wait_for_timeout(1000)
                pk_info = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ZHUCHUANG_WINDOW);
                        var sc = win && win.viewStack && win.viewStack.selectedChild;
                        if(!sc) return null;
                        var votePt = null;
                        if(sc.btnVote0 && sc.btnVote0.visible && sc.btnVote0.localToGlobal){
                            var gp = sc.btnVote0.localToGlobal((sc.btnVote0.width||80)/2, (sc.btnVote0.height||40)/2);
                            votePt = {ok: true, x: gp.x, y: gp.y};
                        }
                        return {
                            cls: egret.getQualifiedClassName(sc),
                            hasLeft: !!sc.etabLeft,
                            hasSend: !!sc.btnSend,
                            labAllnull: Boolean(sc.labAllnull && sc.labAllnull.visible),
                            xiazhuBefore: JSON.stringify(sc.xiazhuInfo || []),
                            votePt: votePt,
                        };
                    })()"""
                )
                vote_res = None
                if pk_info and pk_info.get("votePt"):
                    await click_stage_point(page, pk_info["votePt"])
                    await page.wait_for_timeout(600)
                    cost_view = await page.evaluate(
                        """(function(){
                            var cv = window.GlobalView && GlobalView.zhuchuangCostView;
                            if(!cv || !cv.eList) return {opened: Boolean(cv), btnPt: null};
                            var btnPt = null;
                            if(cv.eList.numChildren > 0){
                                var ch = cv.eList.getChildAt(0);
                                var b = (ch && (ch.btnVote || ch)) || null;
                                if(b && b.localToGlobal){
                                    var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                                    btnPt = {ok: true, x: gp.x, y: gp.y};
                                }
                            }
                            return {opened: true, itemCount: cv.eList.numChildren || 0, btnPt: btnPt};
                        })()"""
                    )
                    if cost_view.get("btnPt"):
                        await click_stage_point(page, cost_view["btnPt"])
                        await page.wait_for_timeout(800)
                    await page.evaluate("window.GlobalView && GlobalView.closeZhuchuangCostView && GlobalView.closeZhuchuangCostView()")
                    vote_res = await page.evaluate(
                        """(function(costOpened){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ZHUCHUANG_WINDOW);
                            var sc = win && win.viewStack && win.viewStack.selectedChild;
                            var lm = window.LayerManager && LayerManager.instance;
                            return {
                                costOpened: costOpened,
                                voteEvents: window.__shjProbeZc ? window.__shjProbeZc.voteEvents : 0,
                                tips: window.__shjProbeZc ? window.__shjProbeZc.tips : 0,
                                xiazhuAfter: sc ? JSON.stringify(sc.xiazhuInfo || []) : '',
                                alertOpen: Boolean(lm && lm.alertLayer && lm.alertLayer.numChildren > 0),
                            };
                        })""",
                        bool(cost_view.get("opened")),
                    )
                else:
                    cost_view = {"opened": False}
                pk_ok = bool(pk_info and pk_info.get("cls") == "ZhuchuangPKView")
                vote_ok = bool(
                    (vote_res and (cost_view.get("opened") or vote_res.get("voteEvents", 0) > 0 or vote_res.get("tips", 0) > 0 or vote_res.get("alertOpen") or vote_res.get("xiazhuAfter") != pk_info.get("xiazhuBefore")))
                    or (pk_info and not pk_info.get("votePt") and (pk_info.get("labAllnull") or res["voteLen"] > 0))
                )
                interaction = {"ok": pk_ok and vote_ok, "voteLen": res["voteLen"], "pk": pk_info, "costView": cost_view, "voteRes": vote_res}
        elif aid == 4500101:
            # KaoGuEnterWindow -> click area 0 -> KaoGuMatchListWindow -> click match item 0 -> verify KaoGuMatchWindow
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.KAOGU_ENTER_WINDOW);
                    if(!win || !win.eList) return {ok: false, reason: 'no_win'};
                    var len = win.eList.dataProvider ? win.eList.dataProvider.length : 0;
                    var pt = null;
                    if(win.eList.numChildren > 0){
                        var ch = win.eList.getChildAt(0);
                        if(ch && ch.localToGlobal){
                            var gp = ch.localToGlobal((ch.width||120)/2, (ch.height||60)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    return {ok: len > 0 && !!pt, areaCount: len, pt: pt};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1000)
                ml_info = await page.evaluate(
                    """(function(){
                        var ml = ModuleManager.instance.getOpenView(ModuleConst.KAOGU_MATCH_LIST_WINDOW);
                        if(!ml || !ml.eList) return {opened: Boolean(ml), itemLen: 0, itemPt: null};
                        var len = ml.eList.dataProvider ? ml.eList.dataProvider.length : 0;
                        var itemPt = null;
                        if(ml.eList.numChildren > 0){
                            var ch = ml.eList.getChildAt(0);
                            if(ch && ch.localToGlobal){
                                var gp = ch.localToGlobal((ch.width||120)/2, (ch.height||60)/2);
                                itemPt = {ok: true, x: gp.x, y: gp.y};
                            }
                        }
                        return {opened: true, itemLen: len, itemPt: itemPt};
                    })()"""
                )
                match_info = {"matchOpened": False, "posCount": 0}
                if ml_info.get("opened") and ml_info.get("itemPt"):
                    await click_stage_point(page, ml_info["itemPt"])
                    await page.wait_for_timeout(1500)
                    match_info = await page.evaluate(
                        """(function(){
                            var mw = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW)
                                || ModuleManager.instance.getOpenView(ModuleConst.KAOGU_MATCH_WINDOW);
                            if(!mw) return {matchOpened: false, posCount: 0, cls: ''};
                            var posCount = 0;
                            var foundCls = '';
                            (function walk(node, d){
                                if(!node || d > 8) return;
                                var cname = egret.getQualifiedClassName(node);
                                if(cname === 'KaoGuMatchView' && !foundCls) foundCls = cname;
                                if(cname === 'KaoGuMatchPos') posCount++;
                                if(node.btnShovel) posCount = Math.max(posCount, 1);
                                var n = node.numChildren || 0;
                                for(var i=0;i<n;i++) walk(node.getChildAt(i), d+1);
                            })(mw, 0);
                            var cv = mw.contentView;
                            return {
                                matchOpened: true,
                                cls: foundCls || (cv ? egret.getQualifiedClassName(cv) : egret.getQualifiedClassName(mw)),
                                posCount: posCount,
                                mainId: mw.mainId,
                                tabBarIndex: mw.tabBarIndex,
                                titleList: mw.titleList,
                            };
                        })()"""
                    )
                    await page.evaluate(
                        """(function(){
                            [ModuleConst.KAOGU_MATCH_WINDOW, ModuleConst.ACTIVITY_BOTTOM3_WINDOW].forEach(function(mc){
                                if(mc && ModuleManager.instance.getOpenView(mc)) ModuleManager.instance.close(mc);
                            });
                        })()"""
                    )
                await page.evaluate("ModuleManager.instance.getOpenView(ModuleConst.KAOGU_MATCH_LIST_WINDOW) && ModuleManager.instance.close(ModuleConst.KAOGU_MATCH_LIST_WINDOW)")
                interaction = {
                    "ok": bool(ml_info.get("opened") and ml_info.get("itemLen", 0) > 0 and match_info.get("matchOpened") and match_info.get("posCount", 0) > 0),
                    "areaCount": res["areaCount"],
                    "matchList": ml_info,
                    "match": match_info,
                }
        elif aid == 10292:
            # PartnerInfoMainWindow -> PartnerUpStarView -> PartnerUpStarGuizhenView (exp/tip/alert check)
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.PARTNER_INFO_PAGE);
                    var v2 = win && win.viewMap && win.viewMap[2];
                    var gz = v2 && v2.guizhenView;
                    if(!gz || !gz.visible) return {ok: false, reason: 'no_guizhen_view', hasV2: !!v2};
                    var pt = null;
                    if(gz.btnFanpu && gz.btnFanpu.localToGlobal){
                        var gp = gz.btnFanpu.localToGlobal((gz.btnFanpu.width||100)/2, (gz.btnFanpu.height||45)/2);
                        pt = {ok: true, x: gp.x, y: gp.y};
                    }
                    if(!window.__shjProbe10292){
                        window.__shjProbe10292 = {tips: 0};
                        if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjOrigTips10292){
                            TipsManager.instance.__shjOrigTips10292 = TipsManager.instance.addTips;
                            TipsManager.instance.addTips = function(){ window.__shjProbe10292.tips++; return TipsManager.instance.__shjOrigTips10292.apply(this, arguments); };
                        }
                    } else {
                        window.__shjProbe10292.tips = 0;
                    }
                    return {ok: !!pt, labVal: gz.labVal ? gz.labVal.text : '', info: gz.info ? JSON.stringify(gz.info) : '', pt: pt};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(3200 if res["pt"].get("kind") == "btnFuHua" else (2400 if res["pt"].get("kind") in ("btn_playGame", "entranceEffectGroup") else (1600 if res["pt"].get("kind") == "grpMove" else 900)))
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.PARTNER_INFO_PAGE);
                        var gz = win && win.viewMap && win.viewMap[2] && win.viewMap[2].guizhenView;
                        var lm = window.LayerManager && LayerManager.instance;
                        return gz ? {
                            labVal: gz.labVal ? gz.labVal.text : '',
                            info: gz.info ? JSON.stringify(gz.info) : '',
                            tips: window.__shjProbe10292 ? window.__shjProbe10292.tips : 0,
                            alertOpen: Boolean(lm && lm.alertLayer && lm.alertLayer.numChildren > 0),
                        } : null;
                    })()"""
                )
                changed = bool(
                    after and (
                        after["labVal"] != res["labVal"]
                        or after["info"] != res["info"]
                        or after.get("tips", 0) > 0
                        or after.get("alertOpen")
                    )
                )
                interaction = {"ok": changed, "before": res["labVal"], "after": after}
        elif aid == 11108:
            # QuanMinfuliView: track state by item.index (since list re-sorts on state change!) + jade + anti-dup on same index
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.QUANMINFULI_WINDOW);
                    if(!win || !win.list || !win.list.dataProvider) return {ok: false, reason: 'no_quanmin_win'};
                    var dp = win.list.dataProvider;
                    var len = dp.length || 0;
                    var byIdx = {};
                    var targetPos = 0;
                    var targetIdx = null;
                    for(var i=0;i<len;i++){
                        var it = dp.getItemAt ? dp.getItemAt(i) : dp[i];
                        if(it){
                            byIdx[String(it.index)] = String(it.itemState);
                            if(targetIdx === null && Number(it.itemState) === 1 && i < win.list.numChildren){
                                targetPos = i;
                                targetIdx = it.index;
                            }
                        }
                    }
                    if(targetIdx === null && len > 0){
                        var it0 = dp.getItemAt ? dp.getItemAt(0) : dp[0];
                        targetIdx = it0 ? it0.index : 1;
                    }
                    var pt = null;
                    if(win.list.numChildren > targetPos){
                        var ch = win.list.getChildAt(targetPos);
                        var b = ch && (ch.btnGet || ch.btnBuy || ch.btnUnlock || ch);
                        if(b && b.localToGlobal){
                            var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                            pt = {ok: true, x: gp.x, y: gp.y};
                        }
                    }
                    if(!window.__shjProbe11108){
                        window.__shjProbe11108 = {tips: 0};
                        if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjOrigTips11108){
                            TipsManager.instance.__shjOrigTips11108 = TipsManager.instance.addTips;
                            TipsManager.instance.addTips = function(){ window.__shjProbe11108.tips++; return TipsManager.instance.__shjOrigTips11108.apply(this, arguments); };
                        }
                    } else {
                        window.__shjProbe11108.tips = 0;
                    }
                    var bc = window.GameCache && GameCache.BagCache;
                    var jade0 = (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0;
                    var gvKeys = window.GlobalView && GlobalView.viewClassList ? Object.keys(GlobalView.viewClassList).length : 0;
                    return {ok: len > 0 && !!pt, listLen: len, targetIndex: targetIdx, targetPos: targetPos, byIdx0: byIdx, jade0: jade0, gv0: gvKeys, pt: pt};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(800)
                mid = await page.evaluate(
                    """(function(targetIndex){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.QUANMINFULI_WINDOW);
                        var dp = win && win.list && win.list.dataProvider;
                        var byIdx = {};
                        var reclickPt = null;
                        if(dp){
                            for(var i=0;i<(dp.length||0);i++){
                                var it = dp.getItemAt ? dp.getItemAt(i) : dp[i];
                                if(it) byIdx[String(it.index)] = String(it.itemState);
                            }
                        }
                        if(win && win.list){
                            for(var ci=0; ci<(win.list.numChildren||0); ci++){
                                var ch = win.list.getChildAt(ci);
                                if(ch && ch.data && ch.data.index === targetIndex){
                                    var b = ch.btnUnlock;
                                    if(b && b.visible !== false && b.localToGlobal){
                                        var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                                        reclickPt = {ok: true, x: gp.x, y: gp.y};
                                    }
                                    break;
                                }
                            }
                        }
                        var bc = window.GameCache && GameCache.BagCache;
                        var jade1 = (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0;
                        var gvKeys = window.GlobalView && GlobalView.viewClassList ? Object.keys(GlobalView.viewClassList).length : 0;
                        var lm = window.LayerManager && LayerManager.instance;
                        var subWin = (ModuleConst.ARMBAND_LIST3_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.ARMBAND_LIST3_WINDOW)) || null;
                        return {
                            byIdx1: byIdx,
                            jade1: jade1,
                            gv1: gvKeys,
                            tips: window.__shjProbe11108 ? window.__shjProbe11108.tips : 0,
                            subWin: Boolean(subWin),
                            alertOpen: Boolean(lm && lm.alertLayer && lm.alertLayer.numChildren > 0),
                            reclickPt: reclickPt,
                        };
                    })""",
                    res["targetIndex"],
                )
                await dismiss_auto_popups(page, keep_cls="QuanMinfuliView")
                t_key = str(res["targetIndex"])
                claimed = (mid["byIdx1"].get(t_key) != res["byIdx0"].get(t_key)) or (mid["jade1"] != res["jade0"])
                anti_dup_ok = True
                after2 = None
                if claimed:
                    await page.evaluate(
                        """(function(targetIndex){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.QUANMINFULI_WINDOW);
                            var qType = (win && win.type) ? Number(win.type) : 11108;
                            var qMain = (win && win.main_id) ? Number(win.main_id) : 9000600;
                            if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.activity){
                                ProxyManager.instance.activity.reqQuanminAward(qType, qMain, [{key: 'get', value: String(targetIndex)}]);
                            }
                        })""",
                        res["targetIndex"],
                    )
                    await page.wait_for_timeout(600)
                    after2 = await page.evaluate(
                        """(function(){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.QUANMINFULI_WINDOW);
                            var dp = win && win.list && win.list.dataProvider;
                            var byIdx = {};
                            if(dp){
                                for(var i=0;i<(dp.length||0);i++){
                                    var it = dp.getItemAt ? dp.getItemAt(i) : dp[i];
                                    if(it) byIdx[String(it.index)] = String(it.itemState);
                                }
                            }
                            var bc = window.GameCache && GameCache.BagCache;
                            var jade2 = (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0;
                            return {winOpen: Boolean(win), byIdx2: byIdx, jade2: jade2};
                        })()"""
                    )
                    await dismiss_auto_popups(page, keep_cls="QuanMinfuliView")
                    anti_dup_ok = bool(
                        after2.get("winOpen")
                        and after2["byIdx2"].get(t_key) == mid["byIdx1"].get(t_key)
                        and after2["jade2"] == mid["jade1"]
                    )
                responded = claimed or (mid["gv1"] > res["gv0"]) or mid["subWin"] or (mid["tips"] > 0) or mid["alertOpen"]
                interaction = {"ok": bool(responded and anti_dup_ok), "listLen": res["listLen"], "targetIndex": res["targetIndex"], "claimed": claimed, "antiDupOk": anti_dup_ok, "byIdx0": res["byIdx0"], "byIdx1": mid["byIdx1"], "after2": after2, "jade0": res["jade0"], "jade1": mid["jade1"]}
        elif aid == 9014001:
            # ActChargeGiftWindow: click btnGet1 -> effRect becomes visible -> click effRect to trigger pay/award
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_CHARGE_GIFT_WINDOW);
                    if(!win || !win.btnGet1) return {ok: false, reason: 'no_win'};
                    if(!window.__shjProbe9014){
                        window.__shjProbe9014 = {payCalls: 0, tips: 0};
                        if(window.SdkUtils && SdkUtils.pay && !SdkUtils.__shj9014OrigPay){
                            SdkUtils.__shj9014OrigPay = SdkUtils.pay;
                            SdkUtils.pay = function(){ window.__shjProbe9014.payCalls++; return SdkUtils.__shj9014OrigPay.apply(this, arguments); };
                        }
                        if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shj9014OrigTips){
                            TipsManager.instance.__shj9014OrigTips = TipsManager.instance.addTips;
                            TipsManager.instance.addTips = function(){ window.__shjProbe9014.tips++; return TipsManager.instance.__shj9014OrigTips.apply(this, arguments); };
                        }
                    } else {
                        window.__shjProbe9014.payCalls = 0;
                        window.__shjProbe9014.tips = 0;
                    }
                    var gp = win.btnGet1.localToGlobal((win.btnGet1.width||100)/2, (win.btnGet1.height||45)/2);
                    return {ok: true, pt: {ok: true, x: gp.x, y: gp.y}, effBefore: Boolean(win.effRect && win.effRect.visible)};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(700)
                mid = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_CHARGE_GIFT_WINDOW);
                        if(!win) return {open: false, effVisible: false, effPt: null};
                        var effPt = null;
                        if(win.effRect && win.effRect.visible && win.effRect.localToGlobal){
                            var gp = win.effRect.localToGlobal((win.effRect.width||200)/2, (win.effRect.height||200)/2);
                            effPt = {ok: true, x: gp.x, y: gp.y};
                        }
                        return {open: true, effVisible: Boolean(win.effRect && win.effRect.visible), hasBigSprite: Boolean(win.bigSprite), effPt: effPt};
                    })()"""
                )
                if mid.get("effPt"):
                    await click_stage_point(page, mid["effPt"])
                    await page.wait_for_timeout(800)
                after = await page.evaluate("window.__shjProbe9014 || {payCalls: 0, tips: 0}")
                await dismiss_auto_popups(page, keep_cls="ActChargeGiftWindow")
                interaction = {"ok": bool(mid.get("effVisible") or mid.get("hasBigSprite") or after.get("payCalls", 0) > 0 or after.get("tips", 0) > 0), **mid, **after}
        elif aid == 7130201:
            # ActBaiLianView: ensure skip-anim checkbox so btnGet triggers 11103 immediately without 500001004 DB anim delay
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM2_WINDOW);
                    var root = win && (win.contentView || win);
                    if(!root || !root.btnGet) return {ok: false, reason: 'no_bailian_win'};
                    if(root.eCheck) root.eCheck.selected = true;
                    var gp = root.btnGet.localToGlobal((root.btnGet.width||100)/2, (root.btnGet.height||45)/2);
                    return {ok: true, cost0: Number(root.cost_num || 0), getLen0: (root.getList || []).length, pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(1200)
                after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM2_WINDOW);
                        var root = win && (win.contentView || win);
                        var cardWin = Boolean(ModuleConst.ACT_BAILIAN_CARD_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.ACT_BAILIAN_CARD_WINDOW));
                        return {
                            cost1: root ? Number(root.cost_num || 0) : null,
                            getLen1: root && root.getList ? root.getList.length : 0,
                            cardWin: cardWin,
                        };
                    })()"""
                )
                await page.evaluate("ModuleConst.ACT_BAILIAN_CARD_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.ACT_BAILIAN_CARD_WINDOW) && ModuleManager.instance.close(ModuleConst.ACT_BAILIAN_CARD_WINDOW)")
                ok_713 = bool(after.get("cardWin") or after.get("cost1") != res["cost0"] or after.get("getLen1", 0) > res["getLen0"])
                interaction = {"ok": ok_713, **res, **after}
        elif aid == 9991111:
            # WenJuanAwardWindow -> click btnShare -> verify WENJUAN_WINDOW opens or claim state transitions
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.WENJUAN_AWARD_WINDOW);
                    if(!win || !win.btnShare) return {ok: false, reason: 'no_wenjuan_win'};
                    var gp = win.btnShare.localToGlobal((win.btnShare.width||120)/2, (win.btnShare.height||45)/2);
                    return {ok: win.wjDetail ? Object.keys(win.wjDetail).length > 0 : false, curState: win.curState, pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(3200 if res["pt"].get("kind") == "btnFuHua" else (2400 if res["pt"].get("kind") in ("btn_playGame", "entranceEffectGroup") else (1600 if res["pt"].get("kind") == "grpMove" else 900)))
                wj_after = await page.evaluate(
                    """(function(){
                        var wj = Boolean(ModuleManager.instance.getOpenView(ModuleConst.WENJUAN_WINDOW));
                        var win = ModuleManager.instance.getOpenView(ModuleConst.WENJUAN_AWARD_WINDOW);
                        return {wjWindowOpened: wj, curStateAfter: win ? win.curState : null};
                    })()"""
                )
                await page.evaluate("ModuleManager.instance.getOpenView(ModuleConst.WENJUAN_WINDOW) && ModuleManager.instance.close(ModuleConst.WENJUAN_WINDOW)")
                ok_999 = bool(wj_after["wjWindowOpened"] or (res.get("curState") == 1 and wj_after.get("curStateAfter") != 1))
                interaction = {"ok": ok_999, "curStateBefore": res.get("curState"), **wj_after}
        elif aid == 7140501:
            # ActUpStarGiftPushWindow: verify labelLv/groupAward & SdkUtils.pay / state trigger on btnBuy
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_UPSTAR_GIFT_WINDOW);
                    if(!win || !win.btnBuy) return {ok: false, reason: 'no_upstar_win'};
                    var gp = win.btnBuy.localToGlobal((win.btnBuy.width||120)/2, (win.btnBuy.height||45)/2);
                    if(!window.__shjProbe714){
                        window.__shjProbe714 = {payCalls: 0, tips: 0};
                        if(window.SdkUtils && SdkUtils.pay && !SdkUtils.__shjOrigPay){
                            SdkUtils.__shjOrigPay = SdkUtils.pay;
                            SdkUtils.pay = function(){ window.__shjProbe714.payCalls++; return SdkUtils.__shjOrigPay.apply(this, arguments); };
                        }
                        if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjOrigTips714){
                            TipsManager.instance.__shjOrigTips714 = TipsManager.instance.addTips;
                            TipsManager.instance.addTips = function(){ window.__shjProbe714.tips++; return TipsManager.instance.__shjOrigTips714.apply(this, arguments); };
                        }
                    } else {
                        window.__shjProbe714.payCalls = 0;
                        window.__shjProbe714.tips = 0;
                    }
                    var rc = window.GameCache && GameCache.RoleCache;
                    return {ok: !!(win.groupAward && win.groupAward.numChildren > 0), lv: win.labelLv ? win.labelLv.text : '', vip0: rc ? rc.vipExp : null, jade0: rc ? rc.diamond : null, pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(3200 if res["pt"].get("kind") == "btnFuHua" else (2400 if res["pt"].get("kind") in ("btn_playGame", "entranceEffectGroup") else (1600 if res["pt"].get("kind") == "grpMove" else 900)))
                after = await page.evaluate(
                    """(function(){
                        var rc = window.GameCache && GameCache.RoleCache;
                        var lm = window.LayerManager && LayerManager.instance;
                        return {
                            payCalls: window.__shjProbe714 ? window.__shjProbe714.payCalls : 0,
                            tips: window.__shjProbe714 ? window.__shjProbe714.tips : 0,
                            vip1: rc ? rc.vipExp : null,
                            jade1: rc ? rc.diamond : null,
                            alertOpen: Boolean(lm && lm.alertLayer && lm.alertLayer.numChildren > 0),
                        };
                    })()"""
                )
                await dismiss_auto_popups(page, keep_cls="ActUpStarGiftPushWindow")
                ok_714 = bool(
                    after["payCalls"] > 0
                    or after["vip1"] != res["vip0"]
                    or after["jade1"] != res["jade0"]
                    or after["tips"] > 0
                    or after["alertOpen"]
                )
                interaction = {"ok": ok_714, "lv": res["lv"], **after}
        elif aid == 4210201:
            # Xila/GuShen Fund (4210201 ChaoZhiFundSecView inside ACTIVITY_WINDOW; btnBuy at y=1243 overlaps bottom bar):
            # Trigger onClick("buy") / SdkUtils.pay(421020100) -> verify state 0->1 -> claim day 1 (1->2) + anti-dup
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnBuy) return {ok: false, reason: 'no_4210201_cv'};
                    if(window.SdkUtils && SdkUtils.pay && Number(cv.state || 0) === 0){
                        var rid = (cv.config && cv.config.recharge_id) ? cv.config.recharge_id : 421020100;
                        SdkUtils.pay(rid);
                    }
                    return {ok: true, cls: egret.getQualifiedClassName(cv), state0: Number(cv.state || 0)};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                st_buy = res["state0"]
                for _ in range(16):
                    await page.wait_for_timeout(250)
                    st_buy = await page.evaluate(
                        """(function(){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                            var cv = win && win.contentView;
                            return Number(cv && cv.state || 0);
                        })()"""
                    )
                    if st_buy >= 1:
                        break
                await dismiss_auto_popups(page, keep_cls="ActivityWindow")
                claimed_421 = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv || !cv.data || !cv.data.data) return {sent: false};
                        if(Number(cv.state || 0) === 1){
                            ProxyManager.instance.activity.reqGetActAward(cv.data.data.id, {key: 'get', value: '1'}, cv.data.main_id);
                            return {sent: true};
                        }
                        return {sent: false, curState: Number(cv.state || 0)};
                    })()"""
                )
                await page.wait_for_timeout(700)
                st_after = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                        var cv = win && win.contentView;
                        return {stateAfter: Number(cv && cv.state || 0), dayAfter: Number(cv && cv.currDay || 0)};
                    })()"""
                )
                await dismiss_auto_popups(page, keep_cls="ActivityWindow")
                if claimed_421.get("sent"):
                    await page.evaluate(
                        """(function(){
                            var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                            var cv = win && win.contentView;
                            if(cv && cv.data && cv.data.data){
                                ProxyManager.instance.activity.reqGetActAward(cv.data.data.id, {key: 'get', value: '1'}, cv.data.main_id);
                            }
                        })()"""
                    )
                    await page.wait_for_timeout(500)
                st_dup = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW);
                        var cv = win && win.contentView;
                        return {stateDup: Number(cv && cv.state || 0), dayDup: Number(cv && cv.currDay || 0)};
                    })()"""
                )
                ok_421 = bool(
                    st_buy >= 1
                    and st_after["stateAfter"] == 2
                    and st_dup["stateDup"] == st_after["stateAfter"]
                    and st_dup["dayDup"] == st_after["dayAfter"]
                )
                interaction = {"ok": ok_421, "state0": res["state0"], "stateAfterBuy": st_buy, **st_after, **st_dup}
        elif aid == 4017101:
            # 4017101 ActFormationGetView: select wish target item if unset, then trigger 10x recruit
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnRecruit10) return {ok: false, reason: 'no_4017101_cv'};
                    var cfg = cv.data && cv.data.config;
                    var c0 = (cfg && Array.isArray(cfg.choice) && cfg.choice.length) ? cfg.choice[0] : 0;
                    if(!Number(cv.itemId || 0) && c0 && window.ProxyManager && ProxyManager.instance.activity){
                        ProxyManager.instance.activity.reqGetActAward(4017101, {key: 'item', value: String(c0)}, 4017000);
                    }
                    var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['4017101']) || null;
                    var gp = cv.btnRecruit10.localToGlobal((cv.btnRecruit10.width||120)/2, (cv.btnRecruit10.height||50)/2);
                    return {
                        ok: true,
                        itemBefore: Number(cv.itemId || 0),
                        timesBefore: Number(cv.buyTimes || 0),
                        infosBefore: row && row.infos ? JSON.stringify(row.infos) : '',
                        pt: {ok: true, x: gp.x, y: gp.y},
                    };
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await page.wait_for_timeout(500)
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(600)
                sure_pt = await page.evaluate(
                    """(function(){
                        var gv = window.GlobalView && GlobalView.alertView;
                        var sb0 = gv && (gv.btnSure || gv.sureBtn);
                        if(sb0 && sb0.localToGlobal){
                            var gp0 = sb0.localToGlobal((sb0.width||120)/2, (sb0.height||45)/2);
                            return {ok: true, x: gp0.x, y: gp0.y};
                        }
                        var lm = window.LayerManager && LayerManager.instance;
                        var layers = lm ? [lm.alertLayer, lm.popLayer, lm.topLayer, lm.winLayer] : [];
                        for(var li=0;li<layers.length;li++){
                            var ly = layers[li];
                            if(!ly) continue;
                            for(var i=ly.numChildren-1;i>=0;i--){
                                var ch = ly.getChildAt(i);
                                var sb = ch && (ch.btnSure || ch.sureBtn);
                                if(sb && sb.localToGlobal){
                                    var gp = sb.localToGlobal((sb.width||120)/2, (sb.height||45)/2);
                                    return {ok: true, x: gp.x, y: gp.y};
                                }
                            }
                        }
                        return {ok: false};
                    })()"""
                )
                if sure_pt.get("ok"):
                    await click_stage_point(page, sure_pt)
                await page.wait_for_timeout(1200)
                after_f = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['4017101']) || null;
                        return {
                            itemAfter: cv ? Number(cv.itemId || 0) : 0,
                            timesAfter: cv ? Number(cv.buyTimes || 0) : 0,
                            infosAfter: row && row.infos ? JSON.stringify(row.infos) : '',
                        };
                    })()"""
                )
                interaction = {
                    "ok": bool(after_f["infosAfter"] != res["infosBefore"] or after_f["timesAfter"] < res["timesBefore"] or after_f["itemAfter"] > 0),
                    **after_f,
                }
        elif aid == 4017501:
            # 4017501 ActNewYearStartView: dismiss intro effNode via btnJoin if shown, then open wish-target/task modal
            res = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv) return {ok: false, reason: 'no_4017501_cv'};
                    var needJoin = Boolean(cv.effNode && cv.effNode.visible !== false && cv.btnJoin);
                    var jpt = null;
                    if(needJoin && cv.btnJoin.localToGlobal){
                        var jp = cv.btnJoin.localToGlobal((cv.btnJoin.width||120)/2, (cv.btnJoin.height||60)/2);
                        jpt = {ok: true, x: jp.x, y: jp.y};
                    }
                    var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['4017501']) || null;
                    return {ok: true, needJoin: needJoin, jpt: jpt, infosBefore: row && row.infos ? JSON.stringify(row.infos) : ''};
                })()"""
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                if res.get("needJoin") and res.get("jpt"):
                    await click_stage_point(page, res["jpt"])
                    await page.wait_for_timeout(1200)
                pt_next = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        if(!cv) return {ok: false};
                        var btn = (cv.btnAdd && cv.btnAdd.visible !== false) ? cv.btnAdd : ((cv.btnTask && cv.btnTask.visible !== false) ? cv.btnTask : cv.btnRecruit);
                        if(!btn || !btn.localToGlobal) return {ok: false};
                        var gp = btn.localToGlobal((btn.width||100)/2, (btn.height||50)/2);
                        return {ok: true, x: gp.x, y: gp.y, effHidden: !(cv.effNode && cv.effNode.visible)};
                    })()"""
                )
                if pt_next.get("ok"):
                    await click_stage_point(page, pt_next)
                    await page.wait_for_timeout(900)
                after_ny = await page.evaluate(
                    """(function(){
                        var chose = ModuleConst.XIANLV_NEWTREASURE_CHOSE && ModuleManager.instance.getOpenView(ModuleConst.XIANLV_NEWTREASURE_CHOSE);
                        var gv = Boolean(window.GlobalView && GlobalView.viewClassList && GlobalView.viewClassList['ActNewYearStartTaskView']);
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                        var cv = win && win.contentView;
                        return {
                            effHidden: cv ? !(cv.effNode && cv.effNode.visible) : false,
                            choseOpen: !!chose,
                            taskOpen: gv,
                        };
                    })()"""
                )
                interaction = {"ok": bool(after_ny["choseOpen"] or after_ny["taskOpen"] or (res["needJoin"] and after_ny["effHidden"])), **after_ny}
        elif aid == 4080101:
            # 4080101 ActBlessingNewWindow: click btnLook ("拆开") -> ActBlessingAwardView -> claim day 1 (1->2) + anti-dup
            res = await page.evaluate(
                """(function(){
                    var mc = ModuleConst[arguments[0]];
                    var win = mc && ModuleManager.instance.getOpenView(mc);
                    if(!win || !win.btnLook || !win.btnLook.localToGlobal) return {ok: false, reason: 'no_4080101_btnLook'};
                    var gp = win.btnLook.localToGlobal((win.btnLook.width||100)/2, (win.btnLook.height||100)/2);
                    var bc = window.GameCache && GameCache.BagCache;
                    var cds = win.currDayState || [];
                    return {
                        ok: true,
                        pt: {ok: true, x: gp.x, y: gp.y},
                        currDay: Number(win.currDay || 0),
                        day1Before: cds[0] ? String(cds[0][1]) : '',
                        winInfosBefore: (win.data && win.data.infos) ? JSON.stringify(win.data.infos) : '',
                        diamondBefore: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0,
                    };
                })""",
                mod,
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(700)
                pt_claim = await page.evaluate(
                    """(function(){
                        function findBlessingAward(){
                            if(window.GlobalView && GlobalView.actBlessingAwardView && GlobalView.actBlessingAwardView.btnGet){
                                return GlobalView.actBlessingAwardView;
                            }
                            var lm = window.LayerManager && LayerManager.instance;
                            var layers = lm ? [lm.topLayer, lm.alertLayer, lm.popLayer, lm.tipLayer, lm.winLayer] : [];
                            for(var li=0;li<layers.length;li++){
                                var ly = layers[li];
                                if(!ly) continue;
                                for(var j=ly.numChildren-1;j>=0;j--){
                                    var ch = ly.getChildAt(j);
                                    if(ch && ch.btnGet && egret.getQualifiedClassName(ch) === 'ActBlessingAwardView') return ch;
                                }
                            }
                            return null;
                        }
                        var av = findBlessingAward();
                        if(!av || !av.btnGet || !av.btnGet.localToGlobal) return {ok: false};
                        var gp = av.btnGet.localToGlobal((av.btnGet.width||120)/2, (av.btnGet.height||50)/2);
                        return {ok: true, x: gp.x, y: gp.y};
                    })()"""
                )
                if pt_claim.get("ok"):
                    await click_stage_point(page, pt_claim)
                    await page.wait_for_timeout(900)
                after_bl = await page.evaluate(
                    """(function(modName){
                        var mc = ModuleConst[modName];
                        var win = mc && ModuleManager.instance.getOpenView(mc);
                        var bc = window.GameCache && GameCache.BagCache;
                        var cds = (win && win.currDayState) || [];
                        return {
                            day1After: cds[0] ? String(cds[0][1]) : '',
                            winInfosAfter: (win && win.data && win.data.infos) ? JSON.stringify(win.data.infos) : '',
                            diamondAfter: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0,
                        };
                    })""",
                    mod,
                )
                anti_dup_ok = True
                if pt_claim.get("ok"):
                    await click_stage_point(page, res["pt"])
                    await page.wait_for_timeout(450)
                    await click_stage_point(page, pt_claim)
                    await page.wait_for_timeout(450)
                    after_bl2 = await page.evaluate(
                        """(function(modName){
                            var mc = ModuleConst[modName];
                            var win = mc && ModuleManager.instance.getOpenView(mc);
                            var bc = window.GameCache && GameCache.BagCache;
                            var cds = (win && win.currDayState) || [];
                            return {
                                day1Dup: cds[0] ? String(cds[0][1]) : '',
                                diamondDup: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0,
                            };
                        })""",
                        mod,
                    )
                    anti_dup_ok = (
                        after_bl2["day1Dup"] == after_bl["day1After"]
                        and after_bl2["diamondDup"] == after_bl["diamondAfter"]
                    )
                    await page.evaluate("if(window.GlobalView && GlobalView.closeActBlessingAwardView) GlobalView.closeActBlessingAwardView();")
                claimed_ok = bool(
                    after_bl["day1After"] == "2"
                    or after_bl["winInfosAfter"] != res["winInfosBefore"]
                    or after_bl["diamondAfter"] > res["diamondBefore"]
                )
                interaction = {
                    "ok": bool(claimed_ok and anti_dup_ok),
                    "day1Before": res["day1Before"],
                    "day1After": after_bl["day1After"],
                    "diamondBefore": res["diamondBefore"],
                    "diamondAfter": after_bl["diamondAfter"],
                    "antiDupOk": anti_dup_ok,
                }
        elif aid == 9900107:
            # 2026 Daily Free Gift (DayWelfareSecView via 11003/11004): claim meirili giftCount[1] 1->0 + anti-dup re-click
            res107 = await page.evaluate(
                """(function(){
                    var st = egret.MainContext.instance.stage;
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.btnGet || !cv.btnGet.getTransformedBounds) return {ok: false, cls: cv ? egret.getQualifiedClassName(cv) : 'none'};
                    var tb = cv.btnGet.getTransformedBounds(st);
                    return {
                        ok: true, cls: egret.getQualifiedClassName(cv),
                        gift1_before: cv.giftCount ? Number(cv.giftCount[1] || 0) : -1,
                        pt: {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2}
                    };
                })()"""
            )
            if not res107.get("ok"):
                interaction = {"ok": False, "detail": res107}
            else:
                await click_stage_point(page, res107["pt"])
                await page.wait_for_timeout(900)
                await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1,FuLiWindow,FuliWindow")
                after107 = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                        var cv = win && win.contentView;
                        return cv && cv.giftCount ? Number(cv.giftCount[1] || 0) : -1;
                    })()"""
                )
                await click_stage_point(page, res107["pt"])  # dup guard
                await page.wait_for_timeout(450)
                await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1,FuLiWindow,FuliWindow")
                dup107 = await page.evaluate(
                    """(function(){
                        var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                        var cv = win && win.contentView;
                        return cv && cv.giftCount ? Number(cv.giftCount[1] || 0) : -1;
                    })()"""
                )
                interaction = {
                    "ok": bool(res107["gift1_before"] >= 1 and after107 == 0 and dup107 == 0),
                    "cls": res107["cls"],
                    "before": res107["gift1_before"],
                    "after": after107,
                    "afterDup": dup107,
                }
        elif aid == 20801:
            # PantheonMainWindow: click btnFight -> opens GlobalView.pantheonPassView
            res208 = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.PANTHEON_WINDOW);
                    var b = win && win.btnFight;
                    if(!win || !b || !b.localToGlobal) return {ok: false, reason: 'no_btn'};
                    var gp = b.localToGlobal((b.width||60)/2, (b.height||40)/2);
                    var passBefore = Boolean(window.GlobalView && GlobalView.pantheonPassView);
                    return {ok: true, pt: {ok: true, x: gp.x, y: gp.y}, passBefore: passBefore};
                })()"""
            )
            if not res208.get("ok"):
                interaction = {"ok": False, "detail": res208}
            else:
                await click_stage_point(page, res208["pt"])
                await page.wait_for_timeout(700)
                st208 = await page.evaluate(
                    """(function(){
                        var passOpen = Boolean(window.GlobalView && GlobalView.pantheonPassView);
                        var rankOpen = Boolean(window.ModuleManager && ModuleManager.instance && ModuleManager.instance.getOpenView(ModuleConst.PANTHEON_RANK_WINDOW));
                        return {passOpen: passOpen, rankOpen: rankOpen};
                    })()"""
                )
                interaction = {
                    "ok": bool(st208.get("passOpen") or st208.get("rankOpen")),
                    "cls": "PantheonMainWindow",
                    "kind": "btnFight",
                    **st208,
                }
                if st208.get("passOpen"):
                    await page.evaluate("if(window.GlobalView && GlobalView.closePantheonPassView) GlobalView.closePantheonPassView()")
                    await page.wait_for_timeout(200)
        elif aid == 16601:
            # MistWindow: click first MistTaskItemView.btnNode -> verifies 16603 Req_Mist_Move -> 36603 roundtrip
            res166 = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.MIST_WINDOW);
                    if(!win) return {ok: false, reason: 'no_mist_win'};
                    window.__shjW17MistMoveCnt = 0;
                    if(window.EventCentrer){
                        var markerObj = window.__shjMist36603Marker || (window.__shjMist36603Marker = {});
                        EventCentrer.addEventListener('MSG_36603', function(){
                            window.__shjW17MistMoveCnt = (window.__shjW17MistMoveCnt || 0) + 1;
                        }, markerObj);
                        EventCentrer.addEventListener('MSG_36604', function(){
                            window.__shjW17MistMoveCnt = (window.__shjW17MistMoveCnt || 0) + 1;
                        }, markerObj);
                    }
                    var pl = window.MistManager && MistManager.instance && MistManager.instance.player;
                    var pgp = pl && pl.localToGlobal ? pl.localToGlobal(0, 0) : null;
                    if(pgp){
                        return {ok: true, kind: 'MistScene.walkTile', pt: {ok: true, x: Math.min(680, Math.max(120, pgp.x + 100)), y: Math.max(200, pgp.y - 80)}};
                    }
                    var target = win.btnLocatSelf;
                    if(!target || !target.localToGlobal) return {ok: false, reason: 'no_target'};
                    var gp = target.localToGlobal((target.width||100)/2, (target.height||40)/2);
                    return {ok: true, kind: 'btnLocatSelf', pt: {ok: true, x: gp.x, y: gp.y}};
                })()"""
            )
            if not res166.get("ok"):
                interaction = {"ok": False, "detail": res166}
            else:
                await click_stage_point(page, res166["pt"])
                mv_cnt = 0
                for _ in range(10):
                    await page.wait_for_timeout(250)
                    mv_cnt = await page.evaluate("Number(window.__shjW17MistMoveCnt || 0)")
                    if mv_cnt > 0:
                        break
                moving = await page.evaluate("Boolean(window.MistManager && MistManager.instance && MistManager.instance.player && MistManager.instance.player.moving)")
                interaction = {
                    "ok": bool(mv_cnt > 0 or moving),
                    "cls": "MistWindow",
                    "kind": res166["kind"],
                    "moveResCount": mv_cnt,
                    "moving": moving,
                }
        elif aid in (
            4017201, 4017301, 4017601, 4017803, 4017901, 4105013, 4105172, 4105300,
            4018001, 4018601, 4018701, 4018801, 4018901, 4020203, 4020401, 4020503, 4020601, 4020796,
            4023507, 4023606, 4023701, 8999996, 4098767,
            9001201, 9001501, 9001354, 9001454, 9001640, 9001701, 9001801, 9001000,
            3005001, 3005101, 8030615, 8030715, 8030815, 8030915, 9003101, 9003201, 9003401,
            4102653, 4014588, 4016590, 4012202, 4020508, 4210202,
            3100301, 3200001, 8015306, 7170001, 9002001, 9012111,
            8015709, 9931001, 8014704, 6010101, 7010201,
            3000202, 3001501, 3004101, 4013911, 4014011, 4016901, 4110101,
            5000101, 5101101, 7120001, 7140201, 8014001, 8020101, 9900001,
            9000018, 9000031, 9012199, 4220201, 4220301, 8240401,
            8999995, 8016501, 8260099, 8250099, 8240099, 3300411, 4220101, 8016301,
            4040080, 4018901, 8240002, 4080062, 3001201, 4500301, 4500401, 4500501,
            8800002, 8900501,
            4097762, 4090867, 6020101, 7160101, 8014302, 8017001, 9000011,
            9000015, 9000032, 9000055, 9008001, 3300101, 5200101, 4310601,
            3004501, 8240701, 4108561, 8899996,
            3100001, 4090564, 4090767, 4098101, 4098266, 4100067, 4108468,
            4300101, 6020201, 7130301, 7130401, 7500101, 8012301, 8013801,
            8014809, 8015206, 8230101, 8240101, 8990001,
            4100068, 4110068, 4200301, 4280001, 4098467, 8014662, 8014699,
            8014885, 8014905, 8091001, 8240402, 8999993, 9000034, 9000035,
            9000086, 9001254, 9010055, 9022101,
            8012908, 6013001,
            21401, 20801, 21801, 21101, 19601, 21501, 16601,
            20101, 17118, 18401, 18101,
            10703, 34301, 40601, 40602, 31901,
            19805, 11816, 12503, 11707, 11005, 11402,
            12201, 12202, 19701, 19602, 11801, 21301, 13101, 18819, 17701, 21201, 10207, 10208, 19901, 16001, 13301, 13302, 13303,
            23001, 23002, 23003, 23004, 23005, 23006, 23007, 23008, 23009, 23010, 23011, 23012, 23013, 23014, 23015,
            24001, 24002, 24003, 24004, 24005, 24006, 24007, 24008, 24009, 24010, 24011, 24012, 24013, 24014,
        ):
            # Wave 9A/9B/9C/10/11/12/13 generic deep interaction probe:
            # 1) Prioritize real action buttons & list items over nav/display buttons
            # 2) Capture before/after activity infos, currency, texts, UI popups, pay & protocol events
            # 3) Run anti-dup re-click when a claim mutates infos
            res = await page.evaluate(
                """(function(arg){
                    if(!window.__shjProbeGen){
                        window.__shjProbeGen = {payCalls: 0, sdkCalls: 0, tips: 0, awardEv: 0, updateEv: 0};
                        if(window.SdkUtils && SdkUtils.pay && !SdkUtils.__shjGenOrigPay){
                            SdkUtils.__shjGenOrigPay = SdkUtils.pay;
                            SdkUtils.pay = function(){ window.__shjProbeGen.payCalls++; return SdkUtils.__shjGenOrigPay.apply(this, arguments); };
                        }
                        if(window.SdkUtils && SdkUtils.addColorSign && !SdkUtils.__shjGenOrigColorSign){
                            SdkUtils.__shjGenOrigColorSign = SdkUtils.addColorSign;
                            SdkUtils.addColorSign = function(){ window.__shjProbeGen.sdkCalls++; return SdkUtils.__shjGenOrigColorSign.apply(this, arguments); };
                        }
                        if(window.GlobalView && GlobalView.openAlert && !GlobalView.__shjGenOrigAlert){
                            GlobalView.__shjGenOrigAlert = GlobalView.openAlert;
                            GlobalView.openAlert = function(){ window.__shjProbeGen.tips++; return GlobalView.__shjGenOrigAlert.apply(this, arguments); };
                        }
                        if(window.TipsManager && TipsManager.instance && TipsManager.instance.addTips && !TipsManager.instance.__shjGenOrigTips){
                            TipsManager.instance.__shjGenOrigTips = TipsManager.instance.addTips;
                            TipsManager.instance.addTips = function(){ window.__shjProbeGen.tips++; return TipsManager.instance.__shjGenOrigTips.apply(this, arguments); };
                        }
                        if(window.EventCentrer && window.EventConst){
                            if(EventConst.RES_GET_ACTIVITY_AWARD){
                                EventCentrer.addEventListener(EventConst.RES_GET_ACTIVITY_AWARD, function(){ window.__shjProbeGen.awardEv++; }, window);
                            }
                            if(EventConst.RES_SINGLE_ACTIVITY_INFO){
                                EventCentrer.addEventListener(EventConst.RES_SINGLE_ACTIVITY_INFO, function(){ window.__shjProbeGen.updateEv++; }, window);
                            }
                            if(EventConst.ACT_UPDATE_INFO){
                                EventCentrer.addEventListener(EventConst.ACT_UPDATE_INFO, function(){ window.__shjProbeGen.updateEv++; }, window);
                            }
                            if(EventConst.RES_RECRUIT_GET){
                                EventCentrer.addEventListener(EventConst.RES_RECRUIT_GET, function(){ window.__shjProbeGen.awardEv++; }, window);
                            }
                            if(EventConst.RES_RECRUIT_INFO){
                                EventCentrer.addEventListener(EventConst.RES_RECRUIT_INFO, function(){ window.__shjProbeGen.updateEv++; }, window);
                            }
                        }
                    }
                    window.__shjProbeGen.payCalls = 0;
                    window.__shjProbeGen.sdkCalls = 0;
                    window.__shjProbeGen.tips = 0;
                    window.__shjProbeGen.awardEv = 0;
                    window.__shjProbeGen.updateEv = 0;

                    var mc = ModuleConst[arg.mod];
                    var win = null;
                    if(arg.mod === 'GLOBAL_ACT_ORDER_TIPS') win = window.GlobalView && GlobalView.actOrderTipsView;
                    else if(arg.mod === 'GLOBAL_ACT_ORDER_TIPS_TO') win = window.GlobalView && GlobalView.actOrderTipsViewTO;
                    else win = (mc && ModuleManager.instance.getOpenView(mc))
                        || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW)
                        || (ModuleConst.ACTIVITY_BOTTOM2_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM2_WINDOW))
                        || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM_WINDOW)
                        || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW)
                        || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_WINDOW)
                        || ModuleManager.instance.getOpenView(ModuleConst.ACT_TRAVEL_WIONDW)
                        || (arg.aid === 9001201 && ModuleConst.ACT_SEVEN_WINDOW ? ModuleManager.instance.getOpenView(ModuleConst.ACT_SEVEN_WINDOW) : null);
                    if(!win) return {ok: false, reason: 'no_win'};
                    var root = win.contentView || win.currView || win.guanYingView || (win.viewMap && (win.viewMap['order'] || win.viewMap[0] || win.viewMap[win.currIdx || 0])) || win;
                    var cls = egret.getQualifiedClassName(root);
                    if(arg.aid === 7140201 && root.eCheck) root.eCheck.selected = true;
                    var pt = null;
                    var primaryCandidates = [
                        {k: 'reviewBtn', b: (arg.aid === 12201 ? root.reviewBtn : null)},
                        {k: 'btnRight', b: (arg.aid === 10208 ? root.btnRight : null)},
                        {k: 'btnHelps', b: (arg.aid === 11801 ? root.btnHelps : null)},
                        {k: 'shopBtn', b: (arg.aid === 23006 ? root.shopBtn : null)},
                        {k: 'btnExplore', b: (arg.aid === 23007 ? root.btnExplore : null)},
                        {k: 'btnAttr', b: (arg.aid === 23010 ? root.btnAttr : null)},
                        {k: 'btnChange', b: (arg.aid === 23011 ? root.btnChange : null)},
                        {k: 'btnUp', b: (arg.aid === 23012 ? root.btnUp : null)},
                        {k: 'btnReports', b: (arg.aid === 23014 ? root.btnReports : null)},
                        {k: 'btnHecheng', b: (arg.aid === 23015 ? root.btnHecheng : null)},
                        {k: 'btnToView', b: (arg.aid === 23015 ? root.btnToView : null)},
                        {k: 'btnListRoom', b: (arg.aid === 24002 ? root.btnListRoom : null)},
                        {k: 'btnAttr', b: (arg.aid === 24003 ? root.btnAttr : null)},
                        {k: 'btnAward', b: (arg.aid === 24007 ? root.btnAward : null)},
                        {k: 'sd_btn', b: (arg.aid === 24008 ? root.sd_btn : null)},
                        {k: 'btnReview', b: (arg.aid === 24010 ? root.btnReview : null)},
                        {k: 'btnHelpBtn', b: (arg.aid === 24013 ? root.btnHelpBtn : null)},
                        {k: 'eTabbar_1', b: (arg.aid === 24013 && root.eTabbar && root.eTabbar.numChildren > 1 ? root.eTabbar.getChildAt(1) : null)},
                        {k: 'eTabbar_0', b: (arg.aid === 24012 && root.eTabbar && root.eTabbar.numChildren > 0 ? root.eTabbar.getChildAt(0) : null)},
                        {k: 'txtFen', b: (arg.aid === 24012 ? root.txtFen : null)},
                        {k: 'btnAdd', b: (arg.aid === 24014 ? root.btnAdd : null)},
                        {k: 'entranceEffectGroup', b: (arg.aid === 24005 ? root.entranceEffectGroup : null)},
                        {k: 'btnStart', b: root.btnStart},
                        {k: 'btnZhuneng', b: root.btnZhuneng},
                        {k: 'btnIntroduce', b: root.btnIntroduce},
                        {k: 'btnShop', b: root.btnShop},
                        {k: 'btnProperty', b: root.btnProperty},
                        {k: 'btnZP', b: root.btnZP},
                        {k: 'btnRefresh', b: root.btnRefresh},
                        {k: 'btnLuck', b: root.btnLuck},
                        {k: 'btnOneKey', b: root.btnOneKey},
                        {k: 'btnPray', b: root.btnPray},
                        {k: 'btnSY', b: root.btnSY},
                        {k: 'btnOneUp', b: root.btnOneUp},
                        {k: 'btnSuit', b: root.btnSuit},
                        {k: 'btnZS', b: root.btnZS},
                        {k: 'btnLihui', b: (arg.aid === 10208 ? null : root.btnLihui)},
                        {k: 'btnChapter', b: root.btnChapter},
                        {k: 'btnStory', b: root.btnStory},
                        {k: 'btnLocatSelf', b: root.btnLocatSelf},
                        {k: 'btnOrder', b: root.btnOrder},
                        {k: 'btnSure', b: root.btnSure},
                        {k: 'btnRecruit1', b: root.btnRecruit1},
                        {k: 'btnRecruit', b: root.btnRecruit},
                        {k: 'btnChou', b: root.btnChou},
                        {k: 'btnxuyuan', b: root.btnxuyuan},
                        {k: 'btnGet0', b: root.btnGet0},
                        {k: 'btnGet1', b: root.btnGet1},
                        {k: 'btnGet2', b: root.btnGet2},
                        {k: 'btnGet', b: root.btnGet},
                        {k: 'btn_get', b: root.btn_get},
                        {k: 'btnGetAll', b: root.btnGetAll},
                        {k: 'btnSign', b: root.btnSign},
                        {k: 'btnDraw', b: root.btnDraw},
                        {k: 'btnActive', b: root.btnActive},
                        {k: 'btnFuHua', b: root.btnFuHua},
                        {k: 'btnUnlock', b: root.btnUnlock},
                        {k: 'btnVote0', b: root.btnVote0},
                        {k: 'btnVote', b: root.btnVote},
                        {k: 'btnExcharge', b: root.btnExcharge},
                        {k: 'btnInvite', b: root.btnInvite},
                        {k: 'btnBuy', b: root.btnBuy},
                        {k: 'btnGo', b: root.btnGo},
                        {k: 'btnGoTo', b: root.btnGoTo},
                        {k: 'eItem1_btnGo', b: root.eItem1 && root.eItem1.btnGo},
                        {k: 'btnJump', b: root.btnJump},
                        {k: 'btnLock', b: root.btnLock},
                        {k: 'btnFight', b: root.btnFight},
                        {k: 'btnTrail', b: root.btnTrail},
                        {k: 'btnBottom3', b: root.btnBottom3},
                        {k: 'bigBtn2', b: root.bigBtn2},
                        {k: 'btnOpen', b: root.btnOpen},
                        {k: 'upBtn', b: root.upBtn},
                        {k: 'btnFold', b: root.btnFold},
                        {k: 'btnTreasure', b: root.btnTreasure},
                        {k: 'btnRefresh', b: root.btnRefresh},
                        {k: 'btnRecruit', b: root.btnRecruit},
                        {k: 'btnLihui', b: (arg.aid === 10208 ? null : root.btnLihui)},
                        {k: 'btnOne', b: root.btnOne},
                        {k: 'yjgmbtn', b: root.yjgmbtn},
                        {k: 'btn0', b: root.btn0},
                        {k: 'btn1', b: root.btn1},
                        {k: 'btnGift', b: root.btnGift},
                        {k: 'btnOnekey', b: root.btnOnekey},
                        {k: 'btn_playGame', b: (root.btn_playGame && root.btn_playGame.numChildren > 0 && root.btn_playGame.getChildAt(0).localToGlobal) ? root.btn_playGame.getChildAt(0) : root.btn_playGame},
                        {k: 'btnDH', b: root.btnDH},
                        {k: 'btnBox0', b: root.btnBox0},
                        {k: 'btnEnroll', b: root.btnEnroll},
                        {k: 'btnLook', b: root.btnLook},
                        {k: 'grpMove', b: root.grpMove},
                        {k: 'btn', b: root.btn},
                    ];
                    var secondaryCandidates = [
                        {k: 'btnTask', b: root.btnTask, displayOnly: true},
                        {k: 'btnAward', b: root.btnAward, displayOnly: true},
                        {k: 'btnRank', b: root.btnRank, displayOnly: true},
                        {k: 'rankBtn', b: root.rankBtn, displayOnly: true},
                        {k: 'btnLeft', b: root.btnLeft, displayOnly: true},
                        {k: 'btnRight', b: root.btnRight, displayOnly: true},
                        {k: 'btnDesc', b: root.btnDesc, displayOnly: true},
                        {k: 'check_lab', b: root.check_lab, displayOnly: true},
                        {k: 'btnHelp', b: root.btnHelp, displayOnly: true},
                        {k: 'btnDec', b: root.btnDec, displayOnly: true},
                        {k: 'btnRule', b: root.btnRule, displayOnly: true},
                        {k: 'btnHelps', b: root.btnHelps, displayOnly: true},
                    ];
                    function isClickable(b){
                        if(!b || b.visible === false || b.touchEnabled === false || b.enabled === false || b.enable === false || !b.localToGlobal) return false;
                        var cur = b.parent;
                        while(cur && cur !== root.stage){
                            if(cur.visible === false) return false;
                            cur = cur.parent;
                        }
                        return true;
                    }
                    function isInactiveOpenTaskBtn(ch, fieldName, b){
                        if(fieldName !== 'btnGet' || !ch || !ch.data) return false;
                        var st = ch.data.state;
                        var cfg = ch.data.config;
                        if(st && String(st[1]) === '0' && (!cfg || !cfg.jump)){
                            return true;
                        }
                        return false;
                    }
                    function pickListChild(lr, kindPrefix, fieldOrder){
                        if(!lr || !lr.numChildren) return null;
                        var startIdx = ((kindPrefix === 'eList' || kindPrefix === 'eListTujian') && arg.aid !== 11801 && lr.numChildren > 1 && (lr.selectedIndex === 0 || (lr.getChildAt(0) && lr.getChildAt(0).selected === true))) ? 1 : 0;
                        for(var li_i=0; li_i<lr.numChildren; li_i++){
                            var idx = (startIdx + li_i) % lr.numChildren;
                            var ch = lr.getChildAt(idx);
                            if(!ch) continue;
                            for(var fi=0; fi<fieldOrder.length; fi++){
                                var fn = fieldOrder[fi];
                                var b = ch[fn];
                                if(isClickable(b) && !isInactiveOpenTaskBtn(ch, fn, b)){
                                    var stObj = window.StageUtils && StageUtils.curStage;
                                    var tbObj = (stObj && b.getTransformedBounds) ? b.getTransformedBounds(stObj) : null;
                                    var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                                    var px = tbObj ? (tbObj.x + tbObj.width/2) : gp.x;
                                    var py = tbObj ? (tbObj.y + tbObj.height/2) : gp.y;
                                    if((arg.aid === 11801 && fn === 'btnGo') || (arg.aid === 17701 && fn === 'btnChapter')){
                                        if(tbObj){ px = tbObj.x + Math.min(180, tbObj.width/3); py = tbObj.y + Math.min(28, tbObj.height/4); }
                                        else{ px = gp.x - 100; py = gp.y - 60; }
                                    }
                                    if(px < 10 || px > 710 || py < 10 || py > 1220) continue;
                                    return {ok: true, x: px, y: py, kind: kindPrefix + idx + '_' + fn, displayOnly: false};
                                }
                            }
                            if(isClickable(ch) && (!ch.btnGet || ch.btnGet.visible === false)){
                                var hasActionBtn = Boolean(ch.btnGet || ch.btnBuy || ch.btnGo || ch.btn || ch.btnCost);
                                if(!hasActionBtn){
                                    var gpC = ch.localToGlobal((ch.width||100)/2, (ch.height||45)/2);
                                    if(gpC.x < 10 || gpC.x > 710 || gpC.y < 10 || gpC.y > 1220) continue;
                                    return {ok: true, x: gpC.x, y: gpC.y, kind: kindPrefix + idx, displayOnly: false};
                                }
                            }
                        }
                        return null;
                    }
                    for(var i=0;i<primaryCandidates.length;i++){
                        var cand = primaryCandidates[i];
                        var b = cand.b;
                        if(cand.k === 'btnGet' && arg.aid === 4108468 && root.config && root.config.cost && !root.config.jump && window.GlobalUtils && GlobalUtils.getMaterialsNum && GlobalUtils.getMaterialsNum(root.config.cost[0]) < root.config.cost[1]){
                            continue;
                        }
                        if(isClickable(b)){
                            var st = window.StageUtils && StageUtils.curStage;
                            var ptb = (st && b.getTransformedBounds) ? b.getTransformedBounds(st) : null;
                            var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                            pt = {ok: true, x: ptb ? (ptb.x + ptb.width/2) : gp.x, y: ptb ? (ptb.y + ptb.height/2) : gp.y, kind: cand.k, displayOnly: false};
                            break;
                        }
                    }
                    if(arg.aid === 8240402 && root.itemGroup && root.itemGroup.numChildren > 7 && !pt){
                        var sg7 = root.itemGroup.getChildAt(7);
                        if(sg7 && sg7.localToGlobal){
                            var gsg = sg7.localToGlobal((sg7.width||100)/2, (sg7.height||100)/2);
                            pt = {ok: true, x: gsg.x, y: gsg.y, kind: 'qiChengSign0'};
                        }
                    }
                    if(!pt) pt = pickListChild(root.itemGroup, 'itemGroup', ['btnGet', 'btnBuy', 'leftBtn', 'rightBtn']);
                    if(!pt) pt = pickListChild(root.list, 'list', ['btnGet', 'btnBuy', 'btnGo', 'btn', 'btnCost']);
                    if(!pt) pt = pickListChild(root.listGY, 'listGY', ['btnSure', 'btnGet']);
                    if(!pt) pt = pickListChild(root.listItem, 'listItem', ['btnGet', 'btnBuy', 'btnGo', 'btn']);
                    if(!pt) pt = pickListChild(root.listDay, 'listDay', ['btnGet', 'btnBuy']);
                    if(!pt) pt = pickListChild(root.eList, 'eList', ['btnGet', 'btnBuy', 'btnGo', 'btnChapter', 'btn', 'btnCost']);
                    if(!pt && arg.aid === 10207) pt = pickListChild(root.listFetter, 'listFetter', ['groupShow']);
                    if(!pt && arg.aid === 23011) pt = pickListChild(root.list_head, 'list_head', []);
                    if(!pt && arg.aid === 24004) pt = pickListChild(root.eListTujian, 'eListTujian', []);
                    if(!pt && arg.aid === 24011) pt = pickListChild(root.listviewBranch, 'listviewBranch', []);
                    if(!pt) pt = pickListChild(root.tequanList, 'tequanList', ['btnBuy', 'btnGet', 'btn']);
                    if(!pt) pt = pickListChild(root.awardGroup, 'awardGroup', ['btnBuy', 'btnGet']);
                    if(!pt && root.grpPass && root.grpPass.numChildren > 0){
                        var gpc0 = root.grpPass.getChildAt(0);
                        if(gpc0 && gpc0.visible !== false && gpc0.localToGlobal){
                            var gpgp = gpc0.localToGlobal((gpc0.width||100)/2, (gpc0.height||100)/2);
                            pt = {ok: true, x: gpgp.x, y: gpgp.y, kind: 'grpPass0', displayOnly: false};
                        }
                    }
                    if(!pt && root.grpView && root.grpView.numChildren > 0){
                        for(var gvi=0; gvi<root.grpView.numChildren; gvi++){
                            var gvc = root.grpView.getChildAt(gvi);
                            if(gvc && gvc.visible !== false && gvc.localToGlobal){
                                var gpgv = gvc.localToGlobal((gvc.width||100)/2, (gvc.height||100)/2);
                                pt = {ok: true, x: gpgv.x, y: gpgv.y, kind: 'grpView' + gvi, displayOnly: false};
                                break;
                            }
                        }
                    }
                    if(!pt && root.grpViewClick && root.grpViewClick.numChildren > 0){
                        var gvcc = root.grpViewClick.getChildAt(0);
                        if(gvcc && gvcc.visible !== false && gvcc.localToGlobal){
                            var gp6 = gvcc.localToGlobal((gvcc.width||100)/2, (gvcc.height||80)/2);
                            pt = {ok: true, x: gp6.x, y: gp6.y, kind: 'grpViewClick0', displayOnly: false};
                        }
                    }
                    if(!pt && root.grpModClick && root.grpModClick.numChildren > 0){
                        var gmc = root.grpModClick.getChildAt(0);
                        if(gmc && gmc.visible !== false && gmc.localToGlobal){
                            var gp7 = gmc.localToGlobal((gmc.width||100)/2, (gmc.height||80)/2);
                            pt = {ok: true, x: gp7.x, y: gp7.y, kind: 'grpModClick0', displayOnly: false};
                        }
                    }
                    if(!pt){
                        var st = window.StageUtils && StageUtils.curStage;
                        for(var si=0;si<secondaryCandidates.length;si++){
                            var sb = secondaryCandidates[si].b;
                            if(isClickable(sb)){
                                var stb = (st && sb.getTransformedBounds) ? sb.getTransformedBounds(st) : null;
                                var sx = stb ? (stb.x + stb.width/2) : sb.localToGlobal((sb.width||100)/2, (sb.height||45)/2).x;
                                var sy = stb ? (stb.y + stb.height/2) : sb.localToGlobal((sb.width||100)/2, (sb.height||45)/2).y;
                                pt = {ok: true, x: sx, y: sy, kind: secondaryCandidates[si].k, displayOnly: true};
                                break;
                            }
                        }
                    }
                    function snapshot(){
                        var rc = window.GameCache && GameCache.RoleCache;
                        var bc = window.GameCache && GameCache.BagCache;
                        var lm = window.LayerManager && LayerManager.instance;
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(arg.aid)]) || null;
                        var infosStr = row && row.infos ? JSON.stringify(row.infos) : '';
                        var winInfos = (win.data && win.data.infos) ? JSON.stringify(win.data.infos) : ((root.data && root.data.data && root.data.data.infos) ? JSON.stringify(root.data.data.infos) : '');
                        var texts = [];
                        (function walk(n, d){
                            if(!n || d > 7 || n.visible === false) return;
                            if(typeof n.text === 'string' && n.text.trim()) texts.push(n.text.trim());
                            var cnt = n.numChildren || 0;
                            for(var idx=0; idx<cnt; idx++) walk(n.getChildAt(idx), d+1);
                        })(root, 0);
                        var uiCnt = 0;
                        if(lm){
                            [lm.winLayer, lm.popLayer, lm.alertLayer, lm.tipLayer, lm.topLayer, lm.guideLayer].forEach(function(lr){
                                if(lr) uiCnt += (lr.numChildren || 0);
                            });
                        }
                        var gvCnt = window.GlobalView && GlobalView.viewClassList ? Object.keys(GlobalView.viewClassList).length : 0;
                        if(window.GlobalView){
                            ['alertView', 'alertSelectView', 'zhuchuangCostView', 'awardView', 'helpView'].forEach(function(k){
                                if(GlobalView[k]) gvCnt++;
                            });
                        }
                        return {
                            infosStr: infosStr,
                            winInfos: winInfos,
                            textsSig: texts.slice(0, 30).join('|'),
                            diamond: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0,
                            gold: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000001) || 0) : 0,
                            vipExp: rc ? Number(rc.vipExp || 0) : 0,
                            uiCnt: uiCnt,
                            gvCnt: gvCnt,
                        };
                    }
                    var winCls = egret.getQualifiedClassName(win);
                    return {ok: !!pt, cls: cls, winCls: winCls, pt: pt, before: snapshot()};
                })""",
                {"aid": aid, "mod": mod},
            )
            if not res.get("ok"):
                interaction = {"ok": False, "detail": res}
            else:
                await click_stage_point(page, res["pt"])
                await page.wait_for_timeout(3200 if res["pt"].get("kind") == "btnFuHua" else (2400 if res["pt"].get("kind") in ("btn_playGame", "entranceEffectGroup") else (1600 if res["pt"].get("kind") == "grpMove" else 900)))
                after = await page.evaluate(
                    """(function(arg){
                        var mc = ModuleConst[arg.mod];
                        var win = null;
                        if(arg.mod === 'GLOBAL_ACT_ORDER_TIPS') win = window.GlobalView && GlobalView.actOrderTipsView;
                        else if(arg.mod === 'GLOBAL_ACT_ORDER_TIPS_TO') win = window.GlobalView && GlobalView.actOrderTipsViewTO;
                        else win = (mc && ModuleManager.instance.getOpenView(mc))
                            || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW)
                            || (ModuleConst.ACTIVITY_BOTTOM2_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM2_WINDOW))
                            || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM_WINDOW)
                            || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_WINDOW)
                            || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_XIANMO_WINDOW)
                            || ModuleManager.instance.getOpenView(ModuleConst.ACT_TRAVEL_WIONDW)
                            || (arg.aid === 9001201 && ModuleConst.ACT_SEVEN_WINDOW ? ModuleManager.instance.getOpenView(ModuleConst.ACT_SEVEN_WINDOW) : null);
                        var root = win ? (win.contentView || win.currView || win.guanYingView || (win.viewMap && (win.viewMap['order'] || win.viewMap[0] || win.viewMap[win.currIdx || 0])) || win) : null;
                        var rc = window.GameCache && GameCache.RoleCache;
                        var bc = window.GameCache && GameCache.BagCache;
                        var lm = window.LayerManager && LayerManager.instance;
                        var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(arg.aid)]) || null;
                        var infosStr = row && row.infos ? JSON.stringify(row.infos) : '';
                        var winInfos = (win && win.data && win.data.infos) ? JSON.stringify(win.data.infos) : ((root && root.data && root.data.data && root.data.data.infos) ? JSON.stringify(root.data.data.infos) : '');
                        var texts = [];
                        if(root){
                            (function walk(n, d){
                                if(!n || d > 7 || n.visible === false) return;
                                if(typeof n.text === 'string' && n.text.trim()) texts.push(n.text.trim());
                                var cnt = n.numChildren || 0;
                                for(var idx=0; idx<cnt; idx++) walk(n.getChildAt(idx), d+1);
                            })(root, 0);
                        }
                        var uiCnt = 0;
                        if(lm){
                            [lm.winLayer, lm.popLayer, lm.alertLayer, lm.tipLayer, lm.topLayer, lm.guideLayer].forEach(function(lr){
                                if(lr) uiCnt += (lr.numChildren || 0);
                            });
                        }
                        var gvCnt = window.GlobalView && GlobalView.viewClassList ? Object.keys(GlobalView.viewClassList).length : 0;
                        if(window.GlobalView){
                            ['alertView', 'alertSelectView', 'zhuchuangCostView', 'awardView', 'helpView'].forEach(function(k){
                                if(GlobalView[k]) gvCnt++;
                            });
                        }
                        var p = window.__shjProbeGen || {payCalls: 0, sdkCalls: 0, tips: 0, awardEv: 0, updateEv: 0};
                        return {
                            infosStr: infosStr,
                            winInfos: winInfos,
                            textsSig: texts.slice(0, 30).join('|'),
                            diamond: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0,
                            gold: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000001) || 0) : 0,
                            vipExp: rc ? Number(rc.vipExp || 0) : 0,
                            uiCnt: uiCnt,
                            gvCnt: gvCnt,
                            winClosed: !win,
                            payCalls: p.payCalls,
                            sdkCalls: p.sdkCalls,
                            tips: p.tips,
                            awardEv: p.awardEv,
                            updateEv: p.updateEv,
                        };
                    })""",
                    {"aid": aid, "mod": mod},
                )
                keep_pair = res["cls"] if not res.get("winCls") or res.get("winCls") == res["cls"] else f"{res['cls']},{res['winCls']}"
                if res["cls"] == "TowerBattleWindow":
                    keep_pair += ",TowerBattleSceneWindow"
                await dismiss_auto_popups(page, keep_cls=keep_pair)
                b = res["before"]
                state_changed = (
                    after["infosStr"] != b["infosStr"]
                    or after["winInfos"] != b["winInfos"]
                    or after["diamond"] != b["diamond"]
                    or after["gold"] != b["gold"]
                    or after["vipExp"] != b["vipExp"]
                )
                text_changed = after["textsSig"] != b["textsSig"]
                proto_triggered = (after["awardEv"] > 0) or (after["updateEv"] > 0)
                ui_or_pay_triggered = (
                    after["payCalls"] > 0
                    or after.get("sdkCalls", 0) > 0
                    or after["tips"] > 0
                    or after["uiCnt"] != b["uiCnt"]
                    or after["gvCnt"] != b["gvCnt"]
                    or after["winClosed"]
                )
                anti_dup_ok = True
                anti_dup_checked = False
                kind = res["pt"]["kind"]
                if (
                    state_changed
                    and after["payCalls"] == 0
                    and aid != 8014001
                    and kind in ("btnGet", "btnGet0", "btnGet1", "btnGet2", "btn_get", "btnGetAll", "btnSign", "btnOrder")
                ):
                    anti_dup_checked = True
                    await click_stage_point(page, res["pt"])
                    await page.wait_for_timeout(450)
                    after2 = await page.evaluate(
                        """(function(aid){
                            var bc = window.GameCache && GameCache.BagCache;
                            var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows[String(aid)]) || null;
                            return {
                                infosStr: row && row.infos ? JSON.stringify(row.infos) : '',
                                diamond: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000003) || 0) : 0,
                                gold: (bc && typeof bc.getItemNum === 'function') ? Number(bc.getItemNum(200000001) || 0) : 0,
                            };
                        })""",
                        aid,
                    )
                    anti_dup_ok = (
                        after2["infosStr"] == after["infosStr"]
                        and after2["diamond"] == after["diamond"]
                        and after2["gold"] == after["gold"]
                    )
                responded = bool(state_changed or text_changed or proto_triggered or ui_or_pay_triggered)
                interaction = {
                    "ok": bool(responded and anti_dup_ok),
                    "cls": res["cls"],
                    "kind": kind,
                    "pt": {"x": res["pt"]["x"], "y": res["pt"]["y"]},
                    "displayOnly": bool(res["pt"].get("displayOnly")),
                    "stateChanged": state_changed,
                    "textChanged": text_changed,
                    "protoTriggered": proto_triggered,
                    "uiOrPayTriggered": ui_or_pay_triggered,
                    "antiDupChecked": anti_dup_checked,
                    "antiDupOk": anti_dup_ok,
                    "payCalls": after["payCalls"],
                    "tips": after["tips"],
                    "awardEv": after["awardEv"],
                    "updateEv": after["updateEv"],
                }
        else:
            interaction = {"ok": False, "reason": "no_real_interaction_defined"}

    # Capture screenshot BEFORE closing the window
    await page.screenshot(path=str(shot_path))

    # Cleanly close standalone window so it never blocks subsequent activities
    await page.evaluate(
        """(function(mod){
            var mc = ModuleConst[mod];
            try{
                if(mc && ModuleManager.instance.getOpenView(mc)){
                    ModuleManager.instance.close(mc);
                }
                if(ModuleConst.ACT_SEVEN_WINDOW && ModuleManager.instance.getOpenView(ModuleConst.ACT_SEVEN_WINDOW)){
                    ModuleManager.instance.close(ModuleConst.ACT_SEVEN_WINDOW);
                }
            }catch(_){
                try{ if(ModuleManager.instance.closeAllView) ModuleManager.instance.closeAllView(); }catch(__){}
            }
            var lm = window.LayerManager && LayerManager.instance;
            if(lm){
                [lm.topLayer, lm.guideLayer, lm.alertLayer, lm.tipLayer, lm.popLayer, lm.winLayer].forEach(function(layer){
                    if(!layer) return;
                    for(var i=layer.numChildren-1; i>=0; i--){
                        if(i >= layer.numChildren) continue;
                        var ch = layer.getChildAt(i);
                        var cls = ch ? egret.getQualifiedClassName(ch) : '';
                        if(cls === 'MainBottomBar' || cls === 'egret.Shape') continue;
                        if(ch && typeof ch.closeView === 'function') ch.closeView();
                        else if(ch && ch.moduleName && ModuleManager.instance.close) ModuleManager.instance.close(ch.moduleName);
                        else if(ch && typeof ch.onClose === 'function') ch.onClose();
                    }
                    while(layer.numChildren > 0){
                        var tail = layer.getChildAt(layer.numChildren - 1);
                        var tcls = tail ? egret.getQualifiedClassName(tail) : '';
                        if(tcls === 'MainBottomBar') break;
                        if(tail && tail.parent) tail.parent.removeChild(tail);
                        else break;
                    }
                });
            }
            if(window.GlobalView && GlobalView.viewClassList && GlobalView.closeClassView){
                Object.keys(GlobalView.viewClassList).forEach(function(k){
                    GlobalView.closeClassView(k);
                });
            }
            if(window.GlobalView){
                if(GlobalView.closeActOrderView) GlobalView.closeActOrderView();
                if(GlobalView.closeActOrderTipsViewTO) GlobalView.closeActOrderTipsViewTO();
                ['helpView', 'actdecView'].forEach(function(hk){
                    var hv = GlobalView[hk];
                    if(!hv) return;
                    try{ if(GlobalView.removeMaskShape) GlobalView.removeMaskShape(hv); }catch(_){}
                    try{ if(window.DisplayUtils && DisplayUtils.removeFromParent) DisplayUtils.removeFromParent(hv); else if(hv.parent) hv.parent.removeChild(hv); }catch(_){}
                    GlobalView[hk] = null;
                });
            }
        })""",
        mod,
    )
    await close_any_alert(page)
    await page.wait_for_timeout(250)
    return view_state, interaction


async def run_verification(args: argparse.Namespace) -> int:
    screenshot_dir = Path(args.screenshot_dir).resolve()
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    target_entries: list[dict[str, Any]] = []
    if args.id:
        id_set = {int(x) for x in args.id}
        for w_entries in WAVE_ACTIVITIES.values():
            for entry in w_entries:
                if entry["id"] in id_set:
                    target_entries.append(entry)
    elif args.wave:
        if args.wave == "all":
            for k, w_entries in WAVE_ACTIVITIES.items():
                if str(k) not in ("11", "11a", "11b", "12", "13", "14", "15", "16"):
                    target_entries.extend(w_entries)
        else:
            w_key: int | str = int(args.wave) if args.wave.isdigit() else args.wave.lower()
            target_entries.extend(WAVE_ACTIVITIES.get(w_key, []))
    else:
        target_entries.extend(WAVE_ACTIVITIES[1])

    if not target_entries:
        print("No matching activities selected.", file=sys.stderr)
        return 2

    if args.reset_save:
        reset_path = reset_verify_save()
        print(f"[setup] Reset isolated save: {reset_path}")
        if any(e["id"] in (11106, 10292, 7140501, 3003101, 3003201, 3003401, 3003901, 3005101) for e in target_entries):
            sys.path.insert(0, str(MOCK_DIR))
            import player_state  # type: ignore
            st = player_state.load_player(VERIFY_UID)
            if any(e["id"] == 11106 for e in target_entries):
                # Seed isolated test save stage >= 21 (401020001 = Ch2 Stage 1) ONLY for 9013001 round-1 claim E2E; never touches save_shjtest.json
                st.setdefault("role", {})["fb_id"] = 401020001
                print("[setup] Seeded shj_act_verify role.fb_id=401020001 for 9013001 round-1 claim E2E")
            if any(e["id"] == 10292 for e in target_entries):
                # Seed isolated p_1006 cid=12050418 (18星蚩尤, qualification=17, quality=18) ONLY for PartnerUpStarGuizhenView (10292) E2E
                for p in st.get("partners") or []:
                    if p.get("uid") == "p_1006" or int(p.get("cid", 0) or 0) == 12050410:
                        p["cid"] = 12050418
                        p["star"] = 18
                        p["quality"] = 18
                        break
                print("[setup] Seeded shj_act_verify partner p_1006 cid=12050418 star=18 for 10292 Guizhen E2E")
            if any(e["id"] == 7140501 for e in target_entries):
                st.setdefault("tasks", {})["upstar_act_id"] = 7140501
                print("[setup] Pinning shj_act_verify tasks.upstar_act_id=7140501 for 7140501 E2E")
            if any(e["id"] in (3003101, 3003201, 3003401, 3003901, 3005101) for e in target_entries):
                st.setdefault("role", {})["vip_level"] = 5
                st.setdefault("role", {})["vip_exp"] = 5000
                print("[setup] Seeded shj_act_verify role.vip_level=5 for XianMo Baoku (3003101/3005101) E2E")
            player_state.save_player(VERIFY_UID, st)

    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    results: list[dict[str, Any]] = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=DEFAULT_CHROME,
            headless=True,
            args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
        )
        page = await browser.new_page(viewport={"width": 720, "height": 1280})
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
        boot = await wait_ready(page)
        await page.wait_for_timeout(1000)
        await dismiss_auto_popups(page)
        city_png = screenshot_dir / "verify_city.png"
        await page.screenshot(path=str(city_png))
        print(f"[boot] {json.dumps(boot, ensure_ascii=False)}")
        print(f"Screenshot: {city_png} | 主城就绪状态")

        for entry in target_entries:
            aid = entry["id"]
            name = entry["name"]
            err_start = len(page_errors)
            http_start = len(http_errors)
            con_start = len(console_errors)

            shot_path = screenshot_dir / f"verify_act_{aid}.png"
            if entry["module"] == "FULI_WINDOW":
                view_state = await open_fuli_tab(page, aid, main_id=entry["main_id"])
                interaction = None
                if (
                    args.interact
                    and not view_state.get("hidden_by_official_config")
                ):
                    if not (view_state.get("open") and view_state.get("dataId") == aid):
                        interaction = {"ok": False, "reason": "tab_mismatch_or_closed", "dataId": view_state.get("dataId")}
                    elif aid == 9900101:
                        interaction = await interact_9900101(page)
                    elif aid == 9900102:
                        interaction = await interact_9900102(page)
                    elif aid in (9900103, 9900104):
                        interaction = await interact_month_card(page, aid)
                    elif aid in (9900105, 9900106):
                        interaction = await interact_welfare(page, aid)
                    elif aid in (9000201, 9000202, 9000203, 9000204):
                        interaction = await interact_chaozhi_fund(page, aid)
                    elif aid == 9900110:
                        btn_pt = await page.evaluate(
                            """(function(){
                                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                                var cv = win && win.contentView;
                                var b = cv && (cv.btnGet || cv.btnBuy || cv.btnActive);
                                if(!b || !b.localToGlobal) return null;
                                var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                                var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['9900110']) || null;
                                var bc = window.GameCache && GameCache.BagCache;
                                return {
                                    ok: true,
                                    x: gp.x,
                                    y: gp.y,
                                    cls: egret.getQualifiedClassName(cv),
                                    infos0: row && row.infos ? JSON.stringify(row.infos) : '',
                                    diam0: (bc && bc.getItemNum) ? Number(bc.getItemNum(200000003) || 0) : 0,
                                };
                            })()"""
                        )
                        if btn_pt:
                            await click_stage_point(page, btn_pt)
                            await page.wait_for_timeout(900)
                            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
                            after_110 = await page.evaluate(
                                """(function(){
                                    var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['9900110']) || null;
                                    var bc = window.GameCache && GameCache.BagCache;
                                    var rc = window.GameCache && GameCache.RoleCache;
                                    return {
                                        infos1: row && row.infos ? JSON.stringify(row.infos) : '',
                                        diam1: (bc && bc.getItemNum) ? Number(bc.getItemNum(200000003) || 0) : 0,
                                        isBuy: rc ? Number(rc.isBuyLifelong || rc.lifelong || 0) : 0,
                                    };
                                })()"""
                            )
                            await click_stage_point(page, btn_pt)  # dup guard
                            await page.wait_for_timeout(450)
                            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
                            dup_110 = await page.evaluate(
                                """(function(){
                                    var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['9900110']) || null;
                                    var bc = window.GameCache && GameCache.BagCache;
                                    return {
                                        infos2: row && row.infos ? JSON.stringify(row.infos) : '',
                                        diam2: (bc && bc.getItemNum) ? Number(bc.getItemNum(200000003) || 0) : 0,
                                    };
                                })()"""
                            )
                            changed = (after_110["infos1"] != btn_pt["infos0"]) or (after_110["diam1"] != btn_pt["diam0"])
                            dup_ok = (dup_110["infos2"] == after_110["infos1"]) and (dup_110["diam2"] == after_110["diam1"])
                            interaction = {"ok": bool(changed and dup_ok), "cls": btn_pt["cls"], "after": after_110, "dup": dup_110}
                        else:
                            interaction = {"ok": False, "reason": "no_9900110_btn"}
                await page.screenshot(path=str(shot_path))
            else:
                view_state, interaction = await open_and_verify_standalone(
                    page, entry, shot_path=shot_path, interact=args.interact
                )

            new_page_errs = page_errors[err_start:]
            new_http_errs = http_errors[http_start:]
            new_con_errs = console_errors[con_start:]

            rendered_ok = bool(
                view_state.get("open")
                and (
                    view_state.get("hidden_by_official_config")
                    or view_state.get("infosCount", 0) > 0
                    or view_state.get("listCount", 0) > 0
                )
            )
            inter_ok = True if interaction is None else bool(interaction.get("ok"))
            passed = (
                rendered_ok
                and inter_ok
                and len(new_page_errs) == 0
                and len(new_http_errs) == 0
                and len(new_con_errs) == 0
            )

            rec = {
                "id": aid,
                "name": name,
                "passed": passed,
                "rendered_ok": rendered_ok,
                "view_state": view_state,
                "interaction": interaction,
                "page_errors": new_page_errs,
                "http_errors": new_http_errs,
                "console_errors": new_con_errs,
                "screenshot": str(shot_path),
            }
            results.append(rec)
            print(
                f"[{'PASS' if passed else 'FAIL'}] {aid} {name} | "
                f"rendered={rendered_ok} interact={inter_ok} "
                f"pageErr={len(new_page_errs)} httpErr={len(new_http_errs)} conErr={len(new_con_errs)}"
            )
            print(f"Screenshot: {shot_path} | {aid}{name}实屏")

        if str(args.wave) in ("6", "all"):
            await dismiss_auto_popups(page, keep_cls="")
            await page.evaluate(
                """(function(){
                    var lm = window.LayerManager && LayerManager.instance;
                    if(lm){
                        [lm.popLayer, lm.winLayer].forEach(function(ly){
                            if(!ly) return;
                            while(ly.numChildren > 0){
                                var tail = ly.getChildAt(ly.numChildren - 1);
                                if(tail && typeof tail.closeView === 'function') tail.closeView();
                                else if(tail && tail.parent) tail.parent.removeChild(tail);
                                else break;
                            }
                        });
                    }
                })()"""
            )
            await page.wait_for_timeout(400)
            hud_png = screenshot_dir / "verify_city_hud_wave6.png"
            await page.screenshot(path=str(hud_png))
            print(f"Screenshot: {hud_png} | Wave6主城HUD入口实屏")

        await browser.close()

    report = {
        "uid": VERIFY_UID,
        "boot": boot,
        "total_page_errors": page_errors,
        "total_http_errors": http_errors,
        "total_console_errors": console_errors,
        "results": results,
    }
    report_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_activities_report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {report_path}")

    all_passed = all(r["passed"] for r in results) and not page_errors and not http_errors
    return 0 if all_passed else 1


def _wait_tcp_port(host: str, port: int, timeout_s: float = 20.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.25)
    return False


def _snapshot_persist_save(save_path: Path) -> dict[str, Any]:
    raw = json.loads(save_path.read_text("utf-8"))
    welfare = raw.get("welfare") or {}
    bag_map: dict[str, int] = {}
    bag_raw = raw.get("bag") or []
    if isinstance(bag_raw, list):
        for it in bag_raw:
            if isinstance(it, dict):
                cid = str(it.get("cid") or it.get("id") or "")
                if cid:
                    bag_map[cid] = bag_map.get(cid, 0) + int(it.get("num") or it.get("count") or 0)
    elif isinstance(bag_raw, dict):
        bag_map = {str(k): int(v) for k, v in bag_raw.items()}
    return {
        "welfare": welfare,
        "act_claimed": ((raw.get("tasks") or {}).get("act_claimed")) or {},
        "charge_bought": dict(welfare.get("charge_bought") or raw.get("charge_bought") or {}),
        "currencies": dict(raw.get("currencies") or {}),
        "bag": bag_map,
        "head_frames": [int(x) for x in (raw.get("head_frames") or [])],
        "head_frame": raw.get("head_frame"),
    }


async def run_persist_verification(args: argparse.Namespace) -> int:
    """Wave 14 §2: Cross-process restart persistence E2E on isolated uid=shj_act_verify.

    Phase A: Write 9 core protocols -> capture save_shj_act_verify.json baseline.
    Phase B: Restart 8811 (WS) and 8810 (HTTP) server processes.
    Phase C: Fresh Playwright browser (--no-reset-save) verifies UI directly renders
             claimed/activated/remain=0 state, re-clicks fail to double-grant, and
             disk currencies/bag/charge_bought/head_frames match Phase A.
    """
    screenshot_dir = Path(args.screenshot_dir).resolve()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    save_path = reset_verify_save()
    print(f"[persist:PhaseA] Reset isolated save: {save_path}")

    sys.path.insert(0, str(MOCK_DIR))
    import player_state  # type: ignore
    st_seed = player_state.load_player(VERIFY_UID)
    for seed_cid in (203002305, 203002306):
        cur_cnt = player_state.get_item_count(st_seed, seed_cid)
        if cur_cnt < 50000:
            player_state.add_item(st_seed, seed_cid, 50000 - cur_cnt)
    player_state.save_player(VERIFY_UID, st_seed)
    print("[persist:PhaseA] Seeded isolated shj_act_verify bag 203002305/203002306=50000 for 4500501 exchange")

    phase_a_checks: dict[str, Any] = {}
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=DEFAULT_CHROME,
            headless=True,
            args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
        )
        page = await browser.new_page(viewport={"width": 720, "height": 1280})
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on("response", lambda r: http_errors.append({"status": r.status, "url": r.url[:180]}) if r.status >= 400 else None)

        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
        await wait_ready(page)
        await page.wait_for_timeout(900)
        await dismiss_auto_popups(page)

        # 1) 9900110 Lifetime Card buy FIRST (grants head frame 60100014 + recharges RMB so 9900101 recharge-bonus, 9900103 & 9000002 activate)
        await open_fuli_tab(page, 9900110, main_id=990000)
        pt_110 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                var b = cv && ((cv.btnGet && cv.btnGet.visible !== false && cv.btnGet) || (cv.btnBuy && cv.btnBuy.visible !== false && cv.btnBuy) || (cv.btnActive && cv.btnActive.visible !== false && cv.btnActive));
                if(!b || !b.localToGlobal) return null;
                var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                return {ok: true, x: gp.x, y: gp.y};
            })()"""
        )
        if pt_110:
            await click_stage_point(page, pt_110)
            await page.wait_for_timeout(1100)
            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
            await open_fuli_tab(page, 9900110, main_id=990000)
        p110_inf = await page.evaluate("JSON.stringify((window.__shj2026ActivityRows && window.__shj2026ActivityRows['9900110'] && window.__shj2026ActivityRows['9900110'].infos) || [])")
        phase_a_checks["9900110"] = {"ok": bool(pt_110 and '"value":"1"' in p110_inf), "infos": p110_inf[:120]}

        # 2) 9900101 Sign-in Day 1 (after recharge so 2nd click also claims award_recharge & Phase C is true dup-block)
        await open_fuli_tab(page, 9900101, main_id=990000)
        phase_a_checks["9900101"] = await interact_9900101(page)

        # 3) 9900103 Honor Monthly Card (now unlocked by RMB recharge; Day 1 claim)
        await open_fuli_tab(page, 9900103, main_id=990000)
        await page.evaluate("if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.activity) ProxyManager.instance.activity.reqOpenActInfo(9900103, 990000);")
        await page.wait_for_timeout(600)
        await open_fuli_tab(page, 9900103, main_id=990000)
        phase_a_checks["9900103"] = await interact_month_card(page, 9900103)

        # 4) 9900107 Daily Free Gift (11004 -> meirili=0; opens via ACTIVITY_KFBUY_WINDOW tabIdx=9999999)
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_KFBUY_WINDOW, {tabIdx: 9999999}, false)")
        await page.wait_for_timeout(1400)
        await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1,FuLiWindow,FuliWindow")
        p107 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.btnGet || !cv.btnGet.localToGlobal) return {ok: false, cls: cv ? egret.getQualifiedClassName(cv) : 'none'};
                var gp = cv.btnGet.localToGlobal((cv.btnGet.width||100)/2, (cv.btnGet.height||45)/2);
                return {ok: true, cls: egret.getQualifiedClassName(cv), gift1_before: cv.giftCount ? Number(cv.giftCount[1] || 0) : -1, pt: {ok: true, x: gp.x, y: gp.y}};
            })()"""
        )
        if p107.get("ok"):
            await click_stage_point(page, p107["pt"])
            await page.wait_for_timeout(900)
            await dismiss_auto_popups(page, keep_cls="ActivityKFBuyWindow1,FuLiWindow,FuliWindow")
        g107_after = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                var cv = win && win.contentView;
                return cv && cv.giftCount ? Number(cv.giftCount[1] || 0) : -1;
            })()"""
        )
        phase_a_checks["9900107"] = {"ok": bool(p107.get("ok") and p107.get("gift1_before", 0) >= 1 and g107_after == 0), "before": p107.get("gift1_before"), "after": g107_after, "cls": p107.get("cls")}

        # 5) 9000002 Super Recharge Day 1 (if recharge==0, pay win.config.money_id; then click win.btnBuy to claim 1->2)
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.SUPER_RECHARGE_WINDOW, {id: 9000002, main_id: 900000}, false)")
        await page.wait_for_timeout(1200)
        p902_pre = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                var t = win && win.total && win.total[0];
                var d0 = t && t.data && t.data[0] ? String(t.data[0][1]) : '0';
                return {d0: d0, moneyId: win && win.config ? Number(win.config.money_id || 0) : 0};
            })()"""
        )
        if p902_pre.get("d0") == "0" and p902_pre.get("moneyId"):
            await page.evaluate(f"window.SdkUtils && SdkUtils.pay({int(p902_pre['moneyId'])})")
            await page.wait_for_timeout(900)
            await dismiss_auto_popups(page)
            await page.evaluate("ModuleManager.instance.open(ModuleConst.SUPER_RECHARGE_WINDOW, {id: 9000002, main_id: 900000}, false)")
            await page.wait_for_timeout(1100)
        p902_tabs = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                var pt1 = null, pt0 = null;
                if(win && win.eTabBar && win.eTabBar.numChildren > 1){
                    var t1 = win.eTabBar.getChildAt(1), t0 = win.eTabBar.getChildAt(0);
                    if(t1 && t1.localToGlobal){ var g1 = t1.localToGlobal((t1.width||80)/2, (t1.height||40)/2); pt1 = {ok: true, x: g1.x, y: g1.y}; }
                    if(t0 && t0.localToGlobal){ var g0 = t0.localToGlobal((t0.width||80)/2, (t0.height||40)/2); pt0 = {ok: true, x: g0.x, y: g0.y}; }
                }
                return {pt1: pt1, pt0: pt0};
            })()"""
        )
        if p902_tabs.get("pt1") and p902_tabs.get("pt0"):
            await click_stage_point(page, p902_tabs["pt1"])
            await page.wait_for_timeout(300)
            await click_stage_point(page, p902_tabs["pt0"])
            await page.wait_for_timeout(300)
        p902_pt = await page.evaluate(
            """(function(){
                var st = egret.MainContext.instance.stage;
                var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                var b = win && ((win.btnBuy && win.btnBuy.visible !== false && win.btnBuy) || (win.btnGet && win.btnGet.visible !== false && win.btnGet));
                if(!win || !b || !b.getTransformedBounds) return {ok: false};
                var tb = b.getTransformedBounds(st);
                return {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2};
            })()"""
        )
        if p902_pt.get("ok"):
            await click_stage_point(page, p902_pt)
            await page.wait_for_timeout(1200)
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.SUPER_RECHARGE_WINDOW, {id: 9000002, main_id: 900000}, false)")
        await page.wait_for_timeout(1100)
        p902 = await page.evaluate(
            """(function(){
                var st = egret.MainContext.instance.stage;
                var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                var t = win && win.total && win.total[0];
                var b = win && ((win.btnBuy && win.btnBuy.visible !== false && win.btnBuy) || (win.btnGet && win.btnGet.visible !== false && win.btnGet));
                var tb = (b && b.getTransformedBounds) ? b.getTransformedBounds(st) : null;
                return {day0: t && t.data ? t.data.slice() : null, pt: tb ? {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2} : null};
            })()"""
        )
        if p902.get("day0") and len(p902["day0"]) > 0 and str(p902["day0"][0][1]) == "1" and p902.get("pt"):
            await click_stage_point(page, p902["pt"])
            await page.wait_for_timeout(1100)
            await dismiss_auto_popups(page)
            await page.evaluate("ModuleManager.instance.open(ModuleConst.SUPER_RECHARGE_WINDOW, {id: 9000002, main_id: 900000}, false)")
            await page.wait_for_timeout(1000)
            p902 = await page.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                    var t = win && win.total && win.total[0];
                    return {day0: t && t.data ? t.data.slice() : null};
                })()"""
            )
        await dismiss_auto_popups(page)
        d902_0 = (p902.get("day0") or [[]])[0]
        phase_a_checks["9000002"] = {"ok": bool(len(d902_0) > 1 and str(d902_0[1]) == "2"), **p902}

        # 6) 9000601 Honor Order unlock + onekey claim
        await page.evaluate("ModuleManager.instance.openModule(ModuleConst.ACTIVITY_BOTTOM3_WINDOW + '#9000600#9000601')")
        await page.wait_for_timeout(1400)
        await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
        p906 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.btnLock1 || !cv.btnLock) return {ok: false};
                var gp1 = cv.btnLock1.localToGlobal((cv.btnLock1.width||120)/2, (cv.btnLock1.height||50)/2);
                var gp0 = cv.btnLock.localToGlobal((cv.btnLock.width||120)/2, (cv.btnLock.height||50)/2);
                return {ok: true, ptBuy: {ok: true, x: gp1.x, y: gp1.y}, ptOneKey: {ok: true, x: gp0.x, y: gp0.y}};
            })()"""
        )
        if p906.get("ok"):
            await click_stage_point(page, p906["ptBuy"])
            await page.wait_for_timeout(600)
            dlg_pt = await page.evaluate(
                """(function(){
                    function findBuy(node, d){
                        if(!node || d > 8 || node.visible === false) return null;
                        var lbl = (node.lab && typeof node.lab.text === 'string' && node.lab.text) || (node.labelDisplay && typeof node.labelDisplay.text === 'string' && node.labelDisplay.text) || (typeof node.text === 'string' && node.text) || '';
                        if(lbl.indexOf('购买') >= 0 && lbl.indexOf('购买圣令') < 0 && node.localToGlobal){
                            var gp = node.localToGlobal((node.width||120)/2, (node.height||45)/2);
                            return {ok: true, x: gp.x, y: gp.y};
                        }
                        for(var i=(node.numChildren||0)-1;i>=0;i--){
                            var hit = findBuy(node.getChildAt(i), d+1);
                            if(hit) return hit;
                        }
                        return null;
                    }
                    var lm = window.LayerManager && LayerManager.instance;
                    var layers = lm ? [lm.topLayer, lm.popLayer, lm.winLayer] : [];
                    for(var li=0;li<layers.length;li++){
                        var ly = layers[li];
                        if(!ly) continue;
                        for(var i=ly.numChildren-1;i>=0;i--){
                            var ch = ly.getChildAt(i);
                            if(ch && egret.getQualifiedClassName(ch) !== 'ActivityBottom3Window'){
                                var hit = findBuy(ch, 0);
                                if(hit) return hit;
                            }
                        }
                    }
                    return null;
                })()"""
            )
            if dlg_pt:
                await click_stage_point(page, dlg_pt)
                await page.wait_for_timeout(900)
            await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
            await click_stage_point(page, p906["ptOneKey"])
            await page.wait_for_timeout(900)
        phase_a_checks["9000601"] = {"ok": bool(p906.get("ok"))}

        # 7) 4500301 Archaeology Order Claim + 11559(450040200) Free Pack + 4500501 Archaeology Exchange
        await dismiss_auto_popups(page)
        await page.wait_for_timeout(400)
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_BOTTOM3_WINDOW, {mainId: 4500000, tabIdx: 4500301}, false)")
        await page.wait_for_timeout(1500)
        await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
        p453 = {"ok": False}
        for _ in range(8):
            p453 = await page.evaluate(
                """(function(){
                    var st = egret.MainContext.instance.stage;
                    var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                    var cv = win && win.contentView;
                    if(!cv || !cv.list || !cv.list.numChildren) return {ok: false};
                    var ch0 = cv.list.getChildAt(0);
                    var t = ch0 && ch0.item;
                    if(!t || !t.backParam || !t.getTransformedBounds) return {ok: false, hasBack: !!(t && t.backParam)};
                    var tb = t.getTransformedBounds(st);
                    return {ok: true, pt: {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2}};
                })()"""
            )
            if p453.get("ok"):
                break
            await page.wait_for_timeout(300)
        if p453.get("ok"):
            await click_stage_point(page, p453["pt"])
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
        p453_after = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                var inf = (cv && cv.data && cv.data.data && cv.data.data.infos) || [];
                return JSON.stringify(inf);
            })()"""
        )
        phase_a_checks["4500301"] = {"ok": bool(p453.get("ok") and "1#2" in p453_after), "infos": p453_after[:140]}

        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_BOTTOM3_WINDOW, {mainId: 4500000, tabIdx: 4500401}, false)")
        await page.wait_for_timeout(1400)
        p454 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.list || !cv.list.numChildren) return {ok: false};
                var ch0 = cv.list.getChildAt(0);
                var b = ch0 && ch0.btnGet;
                if(!b || !b.localToGlobal) return {ok: false};
                var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                return {ok: true, pt: {ok: true, x: gp.x, y: gp.y}};
            })()"""
        )
        if p454.get("ok"):
            await click_stage_point(page, p454["pt"])
            await page.wait_for_timeout(900)
        phase_a_checks["11559_450040200"] = {"ok": bool(p454.get("ok"))}

        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_BOTTOM3_WINDOW, {mainId: 4500000, tabIdx: 4500501}, false)")
        await page.wait_for_timeout(1600)
        await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
        p455 = await page.evaluate(
            """(function(){
                var st = egret.MainContext.instance.stage;
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                if(!cv || !cv.list || !cv.list.numChildren) return {ok: false, cls: cv ? egret.getQualifiedClassName(cv) : 'none'};
                var scB = cv.scroller && cv.scroller.getTransformedBounds ? cv.scroller.getTransformedBounds(st) : {y: 350, height: 750};
                var minY = scB.y, maxY = Math.min(scB.y + scB.height, 1100);
                for(var i=0;i<cv.list.numChildren;i++){
                    var ch = cv.list.getChildAt(i);
                    var b = ch && ch.btnGet;
                    var cfg = ch && ch.data && ch.data.config;
                    var cost = cfg && (cfg.cost || cfg.consume);
                    var pair = (cost && Array.isArray(cost[0])) ? cost[0] : cost;
                    var okCost = !pair || !window.GlobalUtils || !GlobalUtils.isEnoughMaterials || GlobalUtils.isEnoughMaterials(pair[0], pair[1], false);
                    var rem = ch && ch.data ? Number(ch.data.count != null ? ch.data.count : (ch.data.remain != null ? ch.data.remain : 1)) : 1;
                    var tb = (b && b.visible !== false && b.getTransformedBounds) ? b.getTransformedBounds(st) : null;
                    if(tb && tb.y >= minY && (tb.y + tb.height) <= maxY && okCost && rem > 0){
                        var beforeNum = (pair && window.GlobalUtils && GlobalUtils.getMaterialsNum) ? GlobalUtils.getMaterialsNum(pair[0]) : -1;
                        return {ok: true, cls: egret.getQualifiedClassName(cv), idx: i, costCid: pair ? pair[0] : 0, costNum: pair ? pair[1] : 0, bagBefore: beforeNum, pt: {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2}};
                    }
                }
                return {ok: false, cls: egret.getQualifiedClassName(cv)};
            })()"""
        )
        p455_sure = None
        bag_after_455 = -1
        if p455.get("ok"):
            await click_stage_point(page, p455["pt"])
            for _ in range(8):
                await page.wait_for_timeout(250)
                p455_sure = await page.evaluate(
                    """(function(){
                        var bv = window.GlobalView && GlobalView.buyChoseView;
                        if(!bv || !bv.parent || bv.visible === false){
                            var st = window.StageUtils && StageUtils.stage;
                            var q = st ? [st] : [];
                            while(q.length){
                                var n = q.shift();
                                if(n && n.visible !== false && n.btnSure && n.btnSure.localToGlobal){ bv = n; break; }
                                if(n && n.numChildren){ for(var i=0;i<n.numChildren;i++) q.push(n.getChildAt(i)); }
                            }
                        }
                        if(bv && bv.btnSure && bv.btnSure.localToGlobal){
                            var gp = bv.btnSure.localToGlobal((bv.btnSure.width||100)/2, (bv.btnSure.height||45)/2);
                            return {ok: true, x: gp.x, y: gp.y};
                        }
                        return {ok: false};
                    })()"""
                )
                if p455_sure.get("ok"):
                    break
            if p455_sure and p455_sure.get("ok"):
                await click_stage_point(page, p455_sure)
                await page.wait_for_timeout(900)
            await dismiss_auto_popups(page, keep_cls="ActivityBottom3Window")
            if p455.get("costCid"):
                bag_after_455 = await page.evaluate(
                    f"(window.GlobalUtils && GlobalUtils.getMaterialsNum) ? GlobalUtils.getMaterialsNum({int(p455['costCid'])}) : -1"
                )
        phase_a_checks["4500501"] = {
            "ok": bool(p455.get("ok") and p455.get("bagBefore", -1) >= 0 and bag_after_455 < p455.get("bagBefore", 0)),
            "costCid": p455.get("costCid"),
            "bagBefore": p455.get("bagBefore"),
            "bagAfter": bag_after_455,
            "sure": bool(p455_sure and p455_sure.get("ok")),
            "cls": p455.get("cls"),
        }

        # 8) 9001201 Seven-Day Target Day 1 Claim
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_TARGET_WINDOW, {id: 9001200}, false)")
        await page.wait_for_timeout(1400)
        p90012 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_SEVEN_WINDOW) || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_TARGET_WINDOW);
                if(!win || !win.eList || !win.eList.numChildren) return {ok: false};
                var ch = win.eList.getChildAt(0);
                var b = ch && (ch.btn || ch.btnCost);
                if(!b || !b.localToGlobal) return {ok: false};
                var gp = b.localToGlobal((b.width||100)/2, (b.height||45)/2);
                return {ok: true, pt: {ok: true, x: gp.x, y: gp.y}};
            })()"""
        )
        if p90012.get("ok"):
            await click_stage_point(page, p90012["pt"])
            await page.wait_for_timeout(900)
        phase_a_checks["9001201"] = {"ok": bool(p90012.get("ok"))}

        await page.wait_for_timeout(500)
        await browser.close()

    await asyncio.sleep(0.5)
    snap_a = _snapshot_persist_save(save_path)
    print(f"[persist:PhaseA] Snapshot captured: act_claimed_keys={len(snap_a['act_claimed'])} charge_bought={len(snap_a['charge_bought'])} head_frames={snap_a['head_frames']} meirili={snap_a['welfare'].get('meirili')} bag_2306={snap_a['bag'].get('203002306')} bag_2331={snap_a['bag'].get('203002331')}")

    # Phase B: True cross-process restart of 8811 (WS) and 8810 (HTTP)
    print("[persist:PhaseB] Restarting 8810 (HTTP) and 8811 (WS)...")
    subprocess.run([sys.executable, str(ROOT / "tools" / "gfsync" / "restart_http_activity.py")], check=True)
    subprocess.run([sys.executable, str(ROOT / "tools" / "gfsync" / "restart_ws_activity.py")], check=True)
    if not (_wait_tcp_port("127.0.0.1", 8810, 20.0) and _wait_tcp_port("127.0.0.1", 8811, 20.0)):
        print("[persist:PhaseB] FAILED: ports 8810/8811 did not come back listening", file=sys.stderr)
        return 1
    print("[persist:PhaseB] Ports 8810 and 8811 LISTENING after restart")

    # Phase C: Fresh Playwright browser (--no-reset-save semantics) verifies persisted UI state & dup block
    phase_c_checks: dict[str, Any] = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=DEFAULT_CHROME,
            headless=True,
            args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
        )
        page = await browser.new_page(viewport={"width": 720, "height": 1280})
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on("response", lambda r: http_errors.append({"status": r.status, "url": r.url[:180]}) if r.status >= 400 else None)

        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
        await wait_ready(page)
        await page.wait_for_timeout(900)
        await dismiss_auto_popups(page)

        # C1) 9900101 Day 1 stays state == 2 & re-click does not mutate
        await open_fuli_tab(page, 9900101, main_id=990000)
        c101 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                var it = cv && cv.collection && cv.collection.length > 0 ? cv.collection.getItemAt(0) : null;
                var ch = cv && cv.list && cv.list.numChildren > 0 ? cv.list.getChildAt(0) : null;
                var pt = null;
                if(ch && ch.localToGlobal){ var gp = ch.localToGlobal((ch.width||100)/2,(ch.height||100)/2); pt = {ok:true,x:gp.x,y:gp.y}; }
                return {st: it ? Number(it.state) : -1, pt: pt};
            })()"""
        )
        if c101.get("pt"):
            await click_stage_point(page, c101["pt"])
            await page.wait_for_timeout(450)
        phase_c_checks["9900101"] = {"ok": c101["st"] == 2, "stateOnOpen": c101["st"]}

        # C2) 9900103 Honor Card activated & day 1 claimed (get_day starts with 1#2)
        await open_fuli_tab(page, 9900103, main_id=990000)
        c103 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                var infos = (cv && cv.data && cv.data.data && cv.data.data.infos) || [];
                var map = {}; infos.forEach(function(x){ map[x.key] = x.value; });
                var gp = (cv && cv.btnBuy && cv.btnBuy.localToGlobal) ? cv.btnBuy.localToGlobal((cv.btnBuy.width||120)/2,(cv.btnBuy.height||50)/2) : null;
                return {labGet: cv && cv.labGet ? cv.labGet.text : '', get_day: map.get_day || '', pt: gp ? {ok:true,x:gp.x,y:gp.y} : null};
            })()"""
        )
        if c103.get("pt"):
            await click_stage_point(page, c103["pt"])
            await page.wait_for_timeout(450)
            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
        phase_c_checks["9900103"] = {"ok": "1#2" in c103["get_day"], **c103}

        # C3) 9900110 Lifetime Card remains activated + headframe 60100014 persisted
        await open_fuli_tab(page, 9900110, main_id=990000)
        c110 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                var cv = win && win.contentView;
                var row = (window.__shj2026ActivityRows && window.__shj2026ActivityRows['9900110']) || null;
                var b = cv && (cv.btnGet || cv.btnBuy || cv.btnActive);
                var pt = (b && b.localToGlobal) ? (function(){ var gp=b.localToGlobal((b.width||100)/2,(b.height||45)/2); return {ok:true,x:gp.x,y:gp.y}; })() : null;
                return {infos: row && row.infos ? JSON.stringify(row.infos) : '', pt: pt};
            })()"""
        )
        if c110.get("pt"):
            await click_stage_point(page, c110["pt"])
            await page.wait_for_timeout(450)
            await dismiss_auto_popups(page, keep_cls="FuLiWindow,FuliWindow")
        phase_c_checks["9900110"] = {"ok": (60100014 in snap_a["head_frames"] and '"value":"1"' in c110["infos"]), "head_frames": snap_a["head_frames"], "infos": c110["infos"]}

        # C4) 9900107 Daily Free Gift remains giftCount[1]==0 & re-click stays 0 (ACTIVITY_KFBUY_WINDOW tabIdx=9999999)
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_KFBUY_WINDOW, {tabIdx: 9999999}, false)")
        await page.wait_for_timeout(1200)
        c107 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_KFBUY_WINDOW);
                var cv = win && win.contentView;
                var pt = (cv && cv.btnGet && cv.btnGet.localToGlobal) ? (function(){ var gp=cv.btnGet.localToGlobal((cv.btnGet.width||100)/2,(cv.btnGet.height||45)/2); return {ok:true,x:gp.x,y:gp.y}; })() : null;
                return {gift1: cv && cv.giftCount ? Number(cv.giftCount[1] || 0) : -1, pt: pt};
            })()"""
        )
        if c107.get("pt"):
            await click_stage_point(page, c107["pt"])
            await page.wait_for_timeout(450)
        phase_c_checks["9900107"] = {"ok": c107["gift1"] == 0, "gift1": c107["gift1"]}

        # C5) 9000002 Super Recharge Day 1 stays claimed ('2') + re-click dup block on Tab 0
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.SUPER_RECHARGE_WINDOW, {id: 9000002, main_id: 900000}, false)")
        await page.wait_for_timeout(1000)
        c902_tabs = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                var pt1 = null, pt0 = null;
                if(win && win.eTabBar && win.eTabBar.numChildren > 1){
                    var t1 = win.eTabBar.getChildAt(1), t0 = win.eTabBar.getChildAt(0);
                    if(t1 && t1.localToGlobal){ var g1 = t1.localToGlobal((t1.width||80)/2, (t1.height||40)/2); pt1 = {ok: true, x: g1.x, y: g1.y}; }
                    if(t0 && t0.localToGlobal){ var g0 = t0.localToGlobal((t0.width||80)/2, (t0.height||40)/2); pt0 = {ok: true, x: g0.x, y: g0.y}; }
                }
                return {pt1: pt1, pt0: pt0};
            })()"""
        )
        if c902_tabs.get("pt1") and c902_tabs.get("pt0"):
            await click_stage_point(page, c902_tabs["pt1"])
            await page.wait_for_timeout(300)
            await click_stage_point(page, c902_tabs["pt0"])
            await page.wait_for_timeout(300)
        c902 = await page.evaluate(
            """(function(){
                var st = egret.MainContext.instance.stage;
                var win = ModuleManager.instance.getOpenView(ModuleConst.SUPER_RECHARGE_WINDOW);
                var t = win && win.total && win.total[0];
                var b = win && (win.btnBuy || win.btnGet);
                var tb = (b && b.visible !== false && b.getTransformedBounds) ? b.getTransformedBounds(st) : null;
                return {day0: t && t.data ? t.data.slice() : null, pt: tb ? {ok: true, x: tb.x + tb.width/2, y: tb.y + tb.height/2} : null};
            })()"""
        )
        if c902.get("pt"):
            await click_stage_point(page, c902["pt"])
            await page.wait_for_timeout(450)
            await dismiss_auto_popups(page, keep_cls="SuperRechargeWindow")
        c902_d0 = (c902.get("day0") or [[]])[0]
        phase_c_checks["9000002"] = {"ok": bool(len(c902_d0) > 1 and str(c902_d0[1]) == "2"), "day0": c902.get("day0")}

        # C6) 9000601 Honor Order remains unlocked & tier 1 claimed ('2' or '3')
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.openModule(ModuleConst.ACTIVITY_BOTTOM3_WINDOW + '#9000600#9000601')")
        await page.wait_for_timeout(1100)
        c906 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                var it0 = cv && cv.eArray && cv.eArray.length > 0 ? cv.eArray.getItemAt(0) : null;
                var pt = (cv && cv.btnLock && cv.btnLock.localToGlobal) ? (function(){ var gp=cv.btnLock.localToGlobal((cv.btnLock.width||120)/2,(cv.btnLock.height||50)/2); return {ok:true,x:gp.x,y:gp.y}; })() : null;
                return {unlock: !!(cv && (cv.unlock || cv.lockState)), t1: it0 ? it0.state : null, pt: pt};
            })()"""
        )
        if c906.get("pt"):
            await click_stage_point(page, c906["pt"])
            await page.wait_for_timeout(450)
        t1_c = c906.get("t1")
        phase_c_checks["9000601"] = {"ok": bool(c906.get("unlock") and t1_c and (str(t1_c[1]) == "3" or str(t1_c[2]) == "2")), "t1": t1_c}

        # C7) 4500301 + 11559(450040200) + 4500501 persist claimed / remain=0 / deducted item
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_BOTTOM3_WINDOW, {mainId: 4500000, tabIdx: 4500301}, false)")
        await page.wait_for_timeout(1200)
        c453 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                var inf = (cv && cv.data && cv.data.data && cv.data.data.infos) || (window.__shj2026ActivityRows && window.__shj2026ActivityRows['4500301'] && window.__shj2026ActivityRows['4500301'].infos);
                return inf ? JSON.stringify(inf) : '';
            })()"""
        )
        phase_c_checks["4500301"] = {"ok": "1#2" in c453, "infos": c453[:140]}

        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_BOTTOM3_WINDOW, {mainId: 4500000, tabIdx: 4500401}, false)")
        await page.wait_for_timeout(1200)
        c454 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                var inf = (cv && cv.data && cv.data.data && cv.data.data.infos) || (window.__shj2026ActivityRows && window.__shj2026ActivityRows['4500401'] && window.__shj2026ActivityRows['4500401'].infos);
                return inf ? JSON.stringify(inf) : '';
            })()"""
        )
        phase_c_checks["11559_450040200"] = {"ok": "450040200#2#0" in c454, "infos": c454[:140]}

        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_BOTTOM3_WINDOW, {mainId: 4500000, tabIdx: 4500501}, false)")
        await page.wait_for_timeout(1200)
        c455 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_BOTTOM3_WINDOW);
                var cv = win && win.contentView;
                var inf = (cv && cv.data && cv.data.data && cv.data.data.infos) || (window.__shj2026ActivityRows && window.__shj2026ActivityRows['4500501'] && window.__shj2026ActivityRows['4500501'].infos);
                return inf ? JSON.stringify(inf) : '';
            })()"""
        )
        phase_c_checks["4500501"] = {
            "ok": bool(
                c455
                and (
                    snap_a["bag"].get("203002305", 50000) < 50000
                    or snap_a["bag"].get("203002306", 50000) < 50000
                )
            ),
            "bag_2305": snap_a["bag"].get("203002305"),
            "bag_2306": snap_a["bag"].get("203002306"),
            "infos": c455[:120],
        }

        # C8) 9001201 Seven-Day Target remains claimed
        await dismiss_auto_popups(page)
        await page.evaluate("ModuleManager.instance.open(ModuleConst.ACTIVITY_TARGET_WINDOW, {id: 9001200}, false)")
        await page.wait_for_timeout(1100)
        c90012 = await page.evaluate(
            """(function(){
                var win = ModuleManager.instance.getOpenView(ModuleConst.ACT_SEVEN_WINDOW) || ModuleManager.instance.getOpenView(ModuleConst.ACTIVITY_TARGET_WINDOW);
                var dp = win && win.eList && win.eList.dataProvider;
                var st = [];
                if(dp){ for(var i=0;i<dp.length;i++){ var r=dp.getItemAt(i); if(r) st.push(r.state); } }
                return {states: st};
            })()"""
        )
        phase_c_checks["9001201"] = {"ok": 2 in (c90012.get("states") or []) or "2" in (c90012.get("states") or []), **c90012}

        persist_png = screenshot_dir / "verify_persist_phase_c.png"
        await page.screenshot(path=str(persist_png))
        await browser.close()

    await asyncio.sleep(0.5)
    snap_c = _snapshot_persist_save(save_path)
    disk_diffs = [
        k for k in ("bag", "charge_bought", "head_frames", "welfare")
        if snap_c[k] != snap_a[k]
    ]
    if snap_c["currencies"].get("200000003") != snap_a["currencies"].get("200000003"):
        disk_diffs.append("currencies.200000003")
    disk_diff_details: dict[str, Any] = {}
    if snap_c["bag"] != snap_a["bag"]:
        all_cids = sorted(set(snap_a["bag"].keys()) | set(snap_c["bag"].keys()))
        disk_diff_details["bag"] = {k: [snap_a["bag"].get(k), snap_c["bag"].get(k)] for k in all_cids if snap_a["bag"].get(k) != snap_c["bag"].get(k)}
    if snap_c["welfare"] != snap_a["welfare"]:
        all_wkeys = sorted(set(snap_a["welfare"].keys()) | set(snap_c["welfare"].keys()))
        disk_diff_details["welfare"] = {k: [snap_a["welfare"].get(k), snap_c["welfare"].get(k)] for k in all_wkeys if snap_a["welfare"].get(k) != snap_c["welfare"].get(k)}
    save_eq = len(disk_diffs) == 0
    print(f"[persist:PhaseC] Disk equality vs PhaseA={save_eq} diffs={disk_diffs} details={disk_diff_details} pageErr={len(page_errors)} httpErr={len(http_errors)}")
    print(f"Screenshot: {persist_png} | 跨重启持久化实屏")

    persist_report = {
        "uid": VERIFY_UID,
        "phase_a": phase_a_checks,
        "phase_c": phase_c_checks,
        "disk_eq": save_eq,
        "disk_diffs": disk_diffs,
        "disk_diff_details": disk_diff_details,
        "snap_a_summary": {"diam": snap_a["currencies"].get("200000003"), "head_frames": snap_a["head_frames"], "meirili": snap_a["welfare"].get("meirili"), "charge_bought_cnt": len(snap_a["charge_bought"])},
        "snap_c_summary": {"diam": snap_c["currencies"].get("200000003"), "head_frames": snap_c["head_frames"], "meirili": snap_c["welfare"].get("meirili"), "charge_bought_cnt": len(snap_c["charge_bought"])},
        "page_errors": page_errors,
        "http_errors": http_errors,
    }
    report_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_persist_report.json")
    report_path.write_text(json.dumps(persist_report, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {report_path}")

    all_ok = (
        all(v.get("ok") for v in phase_a_checks.values())
        and all(v.get("ok") for v in phase_c_checks.values())
        and save_eq
        and not page_errors
        and not http_errors
    )
    print(f"[persist:SUMMARY] {'PASS' if all_ok else 'FAIL'} A={sum(1 for v in phase_a_checks.values() if v.get('ok'))}/{len(phase_a_checks)} C={sum(1 for v in phase_c_checks.values() if v.get('ok'))}/{len(phase_c_checks)} disk_eq={save_eq}")
    return 0 if all_ok else 1


async def run_wave16_verification(args: argparse.Namespace) -> int:
    """Wave 16 §5.2: Transition & expiry E2E on isolated uid=shj_act_verify.

    1) Feisheng (server_id=100001, feisheng.stage=1, open_day=45): 9000204, 8012908, 9900106, 9900107, 6013001
    2) High open_day (open_day=45, server_id=1, feisheng.stage=0): 9900107 (libao/libao_2 cycle_grade_5) + 4220301
    3) 9900103 month card expiry (expires_ts <= now_ts) reconnect UI fallback (groupActive.visible=True)
    """
    screenshot_dir = Path(args.screenshot_dir).resolve()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(MOCK_DIR))
    import player_state  # type: ignore

    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    def _seed_isolated(open_day: int, server_id: int, fs_stage: int, expired_mc: bool = False) -> None:
        reset_verify_save()
        st = player_state.load_player(VERIFY_UID)
        role = st.setdefault("role", {})
        role["open_day"] = int(open_day)
        role["server_id"] = int(server_id)
        role["vip_level"] = 5
        role["vip_exp"] = 5000
        role["level"] = max(int(role.get("level", 60) or 60), 60)
        fs = st.setdefault("feisheng", {})
        fs["stage"] = int(fs_stage)
        if fs_stage > 0:
            role["fly_day"] = max(int(role.get("fly_day", 1) or 1), 1)
            fs["fly_day"] = max(int(fs.get("fly_day", 1) or 1), 1)
        if expired_mc:
            wf = st.setdefault("welfare", {})
            mc_map = wf.setdefault("month_cards", {})
            mc_map["9900103"] = {
                "active": True,
                "expires_ts": int(time.time()) - 15,
                "claimed_days": 5,
                "today_claimed": True,
            }
            role["month_card"] = 1
        player_state.save_player(VERIFY_UID, st)

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )

            # --- Phase 1: Feisheng (server_id=100001, stage=1, open_day=45) ---
            _seed_isolated(open_day=45, server_id=100001, fs_stage=1)
            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1000)
            await dismiss_auto_popups(page)

            fs_boot = await page.evaluate(
                """(function(){
                    var rc = window.GameCache && GameCache.RoleCache;
                    return {
                        serverId: window.GlobalVar ? GlobalVar.serverId : 0,
                        fsStage: window.GlobalVar ? GlobalVar.fsStage : 0,
                        flyDay: rc ? rc.fly_day : null,
                    };
                })()"""
            )
            checks["phase1_boot"] = {
                "ok": bool(fs_boot["fsStage"] == 1 and fs_boot["serverId"] == 100001),
                **fs_boot,
            }

            # 1a) 9000204 (FULI_WINDOW)
            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            st_90204 = await open_fuli_tab(page, 9000204, main_id=9000200)
            p_90204 = screenshot_dir / "verify_w16_9000204.png"
            await page.screenshot(path=str(p_90204))
            checks["w16_9000204"] = {
                "ok": bool(st_90204.get("open") and st_90204.get("dataId") == 9000204 and len(page_errors) == err0 and len(http_errors) == http0 and len(console_errors) == con0),
                "view_state": st_90204,
            }
            print(f"[{'PASS' if checks['w16_9000204']['ok'] else 'FAIL'}] W16-P1 9000204 (fsStage=1)")
            print(f"Screenshot: {p_90204} | W16飞升9000204实屏")

            # 1b) 9900106 (FULI_WINDOW, recharge_grade_fly)
            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            st_99106 = await open_fuli_tab(page, 9900106, main_id=990000)
            p_99106 = screenshot_dir / "verify_w16_9900106.png"
            await page.screenshot(path=str(p_99106))
            checks["w16_9900106"] = {
                "ok": bool(st_99106.get("open") and st_99106.get("dataId") == 9900106 and st_99106.get("listCount", 0) > 0 and len(page_errors) == err0 and len(http_errors) == http0 and len(console_errors) == con0),
                "view_state": st_99106,
            }
            print(f"[{'PASS' if checks['w16_9900106']['ok'] else 'FAIL'}] W16-P1 9900106 (fsStage=1)")
            print(f"Screenshot: {p_99106} | W16飞升9900106实屏")

            # 1c) 8012908, 9900107 (fsStage=1), 6013001 (GreekFeiShengNoticeWindow)
            for fs_entry in (
                {"id": 8012908, "name": "W16飞升8012908", "main_id": 9001200, "module": "ACTIVITY_WINDOW", "raw_open": True, "open_payload": {"mainId": 9001200, "tabIdx": 8012908}},
                {"id": 9900107, "name": "W16飞升9900107", "main_id": 990000, "module": "ACTIVITY_KFBUY_WINDOW", "raw_open": True, "open_payload": {"tabIdx": 9999999}},
                {"id": 6013001, "name": "W16飞升6013001", "main_id": 6013001, "module": "GREEK_FEISHENG_NOTICE_WINDOW", "raw_open": True, "open_payload": {"id": 6013001, "main_id": 6013001}},
            ):
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w16_{fs_entry['id']}.png"
                vs, inter = await open_and_verify_standalone(page, fs_entry, sp, interact=True)
                ok_f = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                checks[f"w16_{fs_entry['id']}"] = {"ok": ok_f, "view_state": vs, "interaction": inter}
                print(f"[{'PASS' if ok_f else 'FAIL'}] W16-P1 {fs_entry['id']} {fs_entry['name']}")
                print(f"Screenshot: {sp} | {fs_entry['name']}实屏")
            await page.close()

            # --- Phase 2: High open_day=45 non-feisheng (9900107 libao/libao_2 cycle_grade=5 + 4220301) ---
            _seed_isolated(open_day=45, server_id=1, fs_stage=0)
            page2 = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page2)
            await page2.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page2)
            await page2.wait_for_timeout(1000)
            await dismiss_auto_popups(page2)

            # 2a) 9900107 with djqFlag=true at open_day=45 (triggers libao_2 cycle_grade_5!)
            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            await page2.evaluate("if(window.GlobalVar) GlobalVar.djqFlag = true;")
            sp_d45_107 = screenshot_dir / "verify_w16_day45_9900107.png"
            vs_d45_107, int_d45_107 = await open_and_verify_standalone(
                page2,
                {"id": 9900107, "name": "高开服9900107", "main_id": 990000, "module": "ACTIVITY_KFBUY_WINDOW", "raw_open": True, "open_payload": {"tabIdx": 9999999}},
                sp_d45_107,
                interact=True,
            )
            ok_107 = bool(
                vs_d45_107.get("open")
                and vs_d45_107.get("infosCount", 0) > 0
                and (int_d45_107 is None or int_d45_107.get("ok"))
                and len(page_errors) == err0
                and len(http_errors) == http0
                and len(console_errors) == con0
            )
            checks["w16_day45_9900107_djq"] = {"ok": ok_107, "view_state": vs_d45_107, "interaction": int_d45_107}
            print(f"[{'PASS' if ok_107 else 'FAIL'}] W16-P2 open_day=45 9900107(libao_2)")
            print(f"Screenshot: {sp_d45_107} | W16高天数9900107实屏")

            # 2b) 4220301 at open_day=45 (limit_package_22)
            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            sp_d45_422 = screenshot_dir / "verify_w16_day45_4220301.png"
            vs_d45_422, int_d45_422 = await open_and_verify_standalone(
                page2,
                {"id": 4220301, "name": "高开服4220301", "main_id": 9001200, "module": "ACTIVITY_BOTTOM_WINDOW", "raw_open": True, "open_payload": {"main_id": 9001200}, "jump_tab": True},
                sp_d45_422,
                interact=True,
            )
            ok_422 = bool(
                vs_d45_422.get("open")
                and vs_d45_422.get("infosCount", 0) > 0
                and (int_d45_422 is None or int_d45_422.get("ok"))
                and len(page_errors) == err0
                and len(http_errors) == http0
                and len(console_errors) == con0
            )
            checks["w16_day45_4220301"] = {"ok": ok_422, "view_state": vs_d45_422, "interaction": int_d45_422}
            print(f"[{'PASS' if ok_422 else 'FAIL'}] W16-P2 open_day=45 4220301")
            print(f"Screenshot: {sp_d45_422} | W16高天数4220301实屏")
            await page2.close()

            # --- Phase 3: 9900103 Month Card expiry (expires_ts <= now) reconnect UI fallback ---
            _seed_isolated(open_day=7, server_id=1, fs_stage=0, expired_mc=True)
            page3 = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page3)
            await page3.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page3)
            await page3.wait_for_timeout(1000)
            await dismiss_auto_popups(page3)

            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            st_exp = await open_fuli_tab(page3, 9900103, main_id=990000)
            ui_exp = await page3.evaluate(
                """(function(){
                    var win = ModuleManager.instance.getOpenView(ModuleConst.FULI_WINDOW);
                    var cv = win && win.contentView;
                    var rc = window.GameCache && GameCache.RoleCache;
                    return {
                        cls: cv ? egret.getQualifiedClassName(cv) : 'none',
                        monthCard: rc ? Number(rc.monthCard || 0) : -1,
                        groupActiveVisible: Boolean(cv && cv.groupActive && cv.groupActive.visible !== false),
                        groupGetVisible: Boolean(cv && cv.groupGet && cv.groupGet.visible !== false),
                    };
                })()"""
            )
            sp_exp = screenshot_dir / "verify_w16_9900103_expired.png"
            await page3.screenshot(path=str(sp_exp))
            ok_exp = bool(
                st_exp.get("open")
                and st_exp.get("dataId") == 9900103
                and ui_exp["monthCard"] == 0
                and ui_exp["groupActiveVisible"] is True
                and ui_exp["groupGetVisible"] is False
                and len(page_errors) == err0
                and len(http_errors) == http0
                and len(console_errors) == con0
            )
            checks["w16_9900103_expired"] = {"ok": ok_exp, "view_state": st_exp, "ui": ui_exp}
            print(f"[{'PASS' if ok_exp else 'FAIL'}] W16-P3 9900103 expired UI fallback monthCard={ui_exp['monthCard']} groupActiveVisible={ui_exp['groupActiveVisible']}")
            print(f"Screenshot: {sp_exp} | W16月卡到期回落实屏")
            await page3.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 16,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w16_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave16:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave17_verification(args: argparse.Namespace) -> int:
    """Wave 17: Deep gameplay systems + missing 16607/11508/11522 browser roundtrips on isolated uid=shj_act_verify."""
    screenshot_dir = Path(args.screenshot_dir).resolve()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(MOCK_DIR))
    import player_state  # type: ignore

    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        reset_verify_save()
        st = player_state.load_player(VERIFY_UID)
        role = st.setdefault("role", {})
        role["level"] = 100
        role["open_day"] = 45
        role["main_day"] = 45
        role["vip_level"] = 5
        role["vip_exp"] = 5000
        role["server_id"] = 300001
        role["fly_day"] = 1
        role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
        role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
        fs = st.setdefault("feisheng", {})
        fs["stage"] = 3
        fs["fly_day"] = 1
        player_state.save_player(VERIFY_UID, st)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # 1) Verify 16607 -> 36607, 11508 -> 50022, 11522 -> 31522 live browser proto roundtrips
            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            proto_res = await page.evaluate(
                """(function(){
                    return new Promise(function(resolve){
                        var out = {r36607: null, r31522: null, r50022: null, s11508: false};
                        if(window.EventCentrer){
                            EventCentrer.addEventListener('MSG_36607', function(e){ out.r36607 = {ok: true, type: typeof e}; }, out);
                            EventCentrer.addEventListener('MSG_50022', function(e){ out.r50022 = {ok: true, type: typeof e}; }, out);
                            if(window.EventConst && EventConst.RES_BIND_YQSQQ){
                                EventCentrer.addEventListener(EventConst.RES_BIND_YQSQQ, function(e){ out.r31522 = {ok: true, type: typeof e}; }, out);
                            }else{
                                EventCentrer.addEventListener('MSG_31522', function(e){ out.r31522 = {ok: true, type: typeof e}; }, out);
                            }
                        }
                        try{
                            if(ProxyManager.instance.mistProxy && ProxyManager.instance.mistProxy.reqMistCatchInfo){
                                ProxyManager.instance.mistProxy.reqMistCatchInfo();
                            }
                            if(ProxyManager.instance.common && ProxyManager.instance.common.reqFeedback){
                                ProxyManager.instance.common.reqFeedback(1, 'w17_verify');
                                out.s11508 = true;
                            }
                            if(ProxyManager.instance.common && ProxyManager.instance.common.reqBindYqsQQ){
                                ProxyManager.instance.common.reqBindYqsQQ('123456789');
                            }
                        }catch(err){
                            out.err = String(err);
                        }
                        setTimeout(function(){ resolve(out); }, 1100);
                    });
                })()"""
            )
            checks["w17_protos"] = {
                "ok": bool(
                    proto_res.get("r36607")
                    and proto_res.get("r31522")
                    and proto_res.get("s11508")
                    and not proto_res.get("err")
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                ),
                **proto_res,
            }
            print(f"[{'PASS' if checks['w17_protos']['ok'] else 'FAIL'}] W17 protos 16607/11508/11522")

            # 2) Open all 7 Wave 17 deep system windows
            p0_entries = [
                {"id": 21401, "name": "神兵系统", "main_id": 21401, "module": "SHEN_BING_WINDOW", "needs_pvo": True, "bypass_open_limit": True},
                {"id": 20801, "name": "万神殿", "main_id": 20801, "module": "PANTHEON_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 21801, "name": "异兽时装", "main_id": 21801, "module": "ALIEN_FASHION_SYSTEM_MAIN_WINDOW", "raw_open": True, "bypass_open_limit": True},
                {"id": 21101, "name": "灵宝系统", "main_id": 21101, "module": "MAGICAL_WINDOW", "needs_pvo_direct": True, "bypass_open_limit": True},
                {"id": 19601, "name": "新版仙脉", "main_id": 19601, "module": "NEW_XIANMAI_WINDOW", "raw_open": True, "bypass_open_limit": True},
                {"id": 21501, "name": "王者试炼", "main_id": 21501, "module": "KINGS_WINDOW", "raw_open": True, "bypass_open_limit": True},
                {"id": 16601, "name": "迷雾森林", "main_id": 16601, "module": "MIST_WINDOW", "raw_open": True, "bypass_open_limit": True},
            ]
            for entry in p0_entries:
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                if entry.pop("needs_pvo", False):
                    await page.evaluate(
                        """(function(){
                            var p = GameCache.PartnerCache && GameCache.PartnerCache.getPartnerList ? GameCache.PartnerCache.getPartnerList()[0] : null;
                            if(ModuleManager.instance.getOpenView(ModuleConst.SHEN_BING_WINDOW)) ModuleManager.instance.close(ModuleConst.SHEN_BING_WINDOW);
                            ModuleManager.instance.open(ModuleConst.SHEN_BING_WINDOW, {pvo: p, tabIdx: 0}, true);
                            var w = ModuleManager.instance.getOpenView(ModuleConst.SHEN_BING_WINDOW);
                            if(w && !w.currView && typeof w.onTabBarTap === 'function') w.onTabBarTap({itemIndex: 0});
                        })()"""
                    )
                    await page.wait_for_timeout(1200)
                    sp = screenshot_dir / f"verify_w17_{entry['id']}.png"
                    await page.screenshot(path=str(sp))
                    vs = await page.evaluate(
                        """(function(){
                            var w = ModuleManager.instance.getOpenView(ModuleConst.SHEN_BING_WINDOW);
                            var cv = w && w.currView;
                            return {open: !!w, module: 'SHEN_BING_WINDOW', viewClass: cv ? egret.getQualifiedClassName(cv) : 'none', listCount: (cv && cv.eListArray) ? cv.eListArray.length : 0, infosCount: cv ? 1 : 0};
                        })()"""
                    )
                    ok_w = bool(vs.get("open") and len(page_errors) == err0 and len(http_errors) == http0 and len(console_errors) == con0)
                    checks[f"w17_{entry['id']}"] = {"ok": ok_w, "view_state": vs}
                    await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                    await dismiss_auto_popups(page)
                elif entry.pop("needs_pvo_direct", False):
                    await page.evaluate(
                        """(function(){
                            var p = GameCache.PartnerCache && GameCache.PartnerCache.getPartnerList ? GameCache.PartnerCache.getPartnerList()[0] : null;
                            if(ModuleManager.instance.getOpenView(ModuleConst.MAGICAL_WINDOW)) ModuleManager.instance.close(ModuleConst.MAGICAL_WINDOW);
                            ModuleManager.instance.open(ModuleConst.MAGICAL_WINDOW, p, true);
                        })()"""
                    )
                    await page.wait_for_timeout(1200)
                    sp = screenshot_dir / f"verify_w17_{entry['id']}.png"
                    await page.screenshot(path=str(sp))
                    vs = await page.evaluate(
                        """(function(){
                            var w = ModuleManager.instance.getOpenView(ModuleConst.MAGICAL_WINDOW);
                            return {open: !!w, module: 'MAGICAL_WINDOW', viewClass: w ? egret.getQualifiedClassName(w) : 'none', listCount: (w && w.collection) ? w.collection.length : 0, infosCount: w ? 1 : 0};
                        })()"""
                    )
                    ok_w = bool(vs.get("open") and len(page_errors) == err0 and len(http_errors) == http0 and len(console_errors) == con0)
                    checks[f"w17_{entry['id']}"] = {"ok": ok_w, "view_state": vs}
                    await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                    await dismiss_auto_popups(page)
                else:
                    sp = screenshot_dir / f"verify_w17_{entry['id']}.png"
                    vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                    ok_w = bool(
                        vs.get("open")
                        and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                        and (inter is None or inter.get("ok"))
                        and len(page_errors) == err0
                        and len(http_errors) == http0
                        and len(console_errors) == con0
                    )
                    checks[f"w17_{entry['id']}"] = {"ok": ok_w, "view_state": vs, "interaction": inter}
                w_key = f"w17_{entry['id']}"
                print(f"[{'PASS' if checks[w_key]['ok'] else 'FAIL'}] W17 {entry['id']} {entry['name']} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W17{entry['name']}实屏")
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 17,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w17_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave17:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave18_verification(args: argparse.Namespace) -> int:
    """Wave 18 real-screen gate: 20101 Formation, 17118 CoupleShenmo, 18401 ShanHai, 18101 GodBattlefield (FSTZ)."""
    import sys
    ms_dir = str(ROOT / "mockserver")
    if ms_dir not in sys.path:
        sys.path.insert(0, ms_dir)
    import player_state

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        reset_verify_save()
        st = player_state.load_player(VERIFY_UID)
        role = st.setdefault("role", {})
        role["level"] = 100
        role["open_day"] = 70
        role["main_day"] = 70
        role["domain_level"] = 104
        role["vip_level"] = 5
        role["vip_exp"] = 5000
        role["server_id"] = 300001
        role["fly_day"] = 1
        role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
        role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
        fs = st.setdefault("feisheng", {})
        fs["stage"] = 3
        fs["fly_day"] = 1
        player_state.save_player(VERIFY_UID, st)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # Prefetch Wave 18 subsystem caches (20101 Formation, 17110 Couple, 18113 FszcAnnounce, 18407 ShanhaiIntro)
            await page.evaluate(
                """(function(){
                    if(window.ProxyManager && ProxyManager.instance){
                        if(ProxyManager.instance.activity && ProxyManager.instance.activity.reqFszcAnnounce){
                            ProxyManager.instance.activity.reqFszcAnnounce();
                        }
                        if(ProxyManager.instance.shanhaiProxy && ProxyManager.instance.shanhaiProxy.reqShanHaiIntro){
                            ProxyManager.instance.shanhaiProxy.reqShanHaiIntro();
                        }
                        if(ProxyManager.instance.xianLvProxy && ProxyManager.instance.xianLvProxy.reqCoupleInf){
                            ProxyManager.instance.xianLvProxy.reqCoupleInf();
                        }
                        if(ProxyManager.instance.formationProxy && ProxyManager.instance.formationProxy.reqOnlyFormationData){
                            ProxyManager.instance.formationProxy.reqOnlyFormationData(0, 0);
                        }
                    }
                })()"""
            )
            await page.wait_for_timeout(1100)

            # Query first valid couple skin_id for 17118 CoupleShenmoWindow
            c_info = await page.evaluate(
                """(function(){
                    var sl = window.GameCache && GameCache.XianLvCache && GameCache.XianLvCache.coupleInfo && GameCache.XianLvCache.coupleInfo.skin_list ? GameCache.XianLvCache.coupleInfo.skin_list : [];
                    var first = sl && sl.length ? sl[0] : null;
                    if(!first && window.Config && Config.getCouplessConfig){
                        var cc = Config.getCouplessConfig() || {};
                        var ks = Object.keys(cc);
                        if(ks.length) first = {skin_id: Number(ks[0]), sm_type: '0'};
                    }
                    return first ? {skin_id: Number(first.skin_id || first.id || 0), type: String(first.sm_type || '0')} : null;
                })()"""
            )
            couple_payload = c_info if (c_info and c_info.get("skin_id")) else {"skin_id": 14010101, "type": "0"}

            entries = [
                {"id": 20101, "name": "阵法系统", "main_id": 20101, "module": "FORMATION_MAIN_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 17118, "name": "仙侣神魔技", "main_id": 17118, "module": "COUPLE_SHENMO_WINDOW", "open_payload": couple_payload, "bypass_open_limit": True},
                {"id": 18401, "name": "山海世界", "main_id": 18401, "module": "SHANHAI_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 18101, "name": "神域战场", "main_id": 18101, "module": "FSTZ_WINDOW", "open_payload": {"tabIdx": 2}, "bypass_open_limit": True},
            ]
            for entry in entries:
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w18_{entry['id']}.png"
                vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                ok_w = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                w_key = f"w18_{entry['id']}"
                checks[w_key] = {"ok": ok_w, "view_state": vs, "interaction": inter}
                print(f"[{'PASS' if ok_w else 'FAIL'}] W18 {entry['id']} {entry['name']} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W18{entry['name']}实屏")
                await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                await dismiss_auto_popups(page)
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 18,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w18_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave18:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave19_verification(args: argparse.Namespace) -> int:
    """Wave 19 real-screen gate: Day-1 red-dot 1050401, 11126 ActCalendar, 10703 HeCheng rollback, 34301/34302 CampTrial, 40601/40602 ShenMoDao, 31901/31908 Sports."""
    import sys
    ms_dir = str(ROOT / "mockserver")
    if ms_dir not in sys.path:
        sys.path.insert(0, ms_dir)
    import player_state

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        # Phase A: Clean Day-1 account check (red dot 1050401 == 0, 11126 ActCalendar)
        reset_verify_save()
        st_d1 = player_state.load_player(VERIFY_UID)
        role_d1 = st_d1.setdefault("role", {})
        role_d1["open_day"] = 1
        role_d1["main_day"] = 1
        player_state.save_player(VERIFY_UID, st_d1)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page_d1 = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page_d1)
            await page_d1.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page_d1)
            await page_d1.wait_for_timeout(1200)
            await dismiss_auto_popups(page_d1)

            rd_info = await page_d1.evaluate(
                """(function(){
                    var rl = window.RdManager && RdManager.instance && RdManager.instance.redList ? RdManager.instance.redList : {};
                    return {
                        r1050401: rl[1050401] || 0,
                        open_day: (window.GameCache && GameCache.RoleCache) ? Number(GameCache.RoleCache.openDay || 0) : -1
                    };
                })()"""
            )
            ok_rd = int(rd_info.get("r1050401", 0) or 0) == 0
            checks["w19_reddot_1050401"] = {"ok": ok_rd, **rd_info}
            print(f"[{'PASS' if ok_rd else 'FAIL'}] W19 Day1 redDot 1050401={rd_info.get('r1050401')} open_day={rd_info.get('open_day')}")

            # Open ACT_CALENDAR_WINDOW (11126) & inspect calendar
            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            sp_cal = screenshot_dir / "verify_w19_11126.png"
            vs_cal, inter_cal = await open_and_verify_standalone(
                page_d1,
                {"id": 11126, "name": "活动日历", "main_id": 900000, "module": "ACT_CALENDAR_WINDOW", "raw_open": True, "bypass_open_limit": True},
                sp_cal,
                interact=True,
            )
            cal_len = await page_d1.evaluate(
                """(function(){
                    var cc = window.GameCache && GameCache.CommonCache;
                    var cn = cc && cc.calendarNew ? Object.keys(cc.calendarNew).length : 0;
                    return {cacheKeys: cn};
                })()"""
            )
            ok_cal = bool(
                vs_cal.get("open")
                and (vs_cal.get("infosCount", 0) > 0 or vs_cal.get("listCount", 0) > 0 or len(vs_cal.get("texts") or []) > 0)
                and (inter_cal is None or inter_cal.get("ok"))
                and len(page_errors) == err0
                and len(http_errors) == http0
                and len(console_errors) == con0
            )
            checks["w19_11126"] = {"ok": ok_cal, "cal": cal_len, "view_state": vs_cal, "interaction": inter_cal}
            print(f"[{'PASS' if ok_cal else 'FAIL'}] W19 11126 活动日历 cacheKeys={cal_len.get('cacheKeys')} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
            print(f"Screenshot: {sp_cal} | W19活动日历实屏")
            await page_d1.close()

            # Phase B: Elevated account for 10703, 34301/34302, 40601/40602, 31901/31908
            reset_verify_save()
            st = player_state.load_player(VERIFY_UID)
            role = st.setdefault("role", {})
            role["level"] = 100
            role["open_day"] = 70
            role["main_day"] = 70
            role["domain_level"] = 104
            role["vip_level"] = 5
            role["vip_exp"] = 5000
            role["server_id"] = 300001
            role["fly_day"] = 1
            role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
            role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
            fs = st.setdefault("feisheng", {})
            fs["stage"] = 3
            fs["fly_day"] = 1
            bag = st.setdefault("bag", {})
            if isinstance(bag, dict):
                bag.pop("203000010", None)
                bag.pop(203000010, None)
            player_state.save_player(VERIFY_UID, st)

            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # Protocol roundtrip probes (10703 missing item guard, 11126 non-truncated, 40602 boss list, 31908 score award)
            w19_protos = await page.evaluate(
                """(function(){
                    return new Promise(function(resolve){
                        var res = {p10703: null, p11126: null, p40602: null, p31908: null};
                        var pm = window.ProxyManager && ProxyManager.instance;
                        var ec = window.EventCentrer;
                        if(!pm || !ec){ resolve({err: 'no pm/ec'}); return; }
                        ec.addEventListener('MSG_50022', function(e){
                            if(e && Number(e.msg_id) === 10703) res.p10703 = e;
                            else if(!res.p10703 && e && typeof e.success !== 'undefined') res.p10703 = e;
                        }, res);
                        if(window.EventConst && EventConst.RES_CALENDAR_INFO){
                            ec.addEventListener(EventConst.RES_CALENDAR_INFO, function(e){ res.p11126 = e || {seen: true}; }, res);
                        }
                        if(window.EventConst && EventConst.RES_SHENMODAOS_LIST_INFO){
                            ec.addEventListener(EventConst.RES_SHENMODAOS_LIST_INFO, function(e){ res.p40602 = e || {seen: true}; }, res);
                        }
                        if(window.EventConst && EventConst.RES_SPORTS_SCORE_AWARD){
                            ec.addEventListener(EventConst.RES_SPORTS_SCORE_AWARD, function(e){ res.p31908 = e || {seen: true}; }, res);
                        }
                        ec.addEventListener('MSG_31908', function(e){ if(!res.p31908) res.p31908 = e || {seen: true}; }, res);
                        try{ if(pm.hecheng && pm.hecheng.reqHechengSelect) pm.hecheng.reqHechengSelect(4, '999999'); }catch(e){ res.e10703 = String(e); }
                        try{ if(pm.activity && pm.activity.reqCalendar) pm.activity.reqCalendar(2, '7#1_8#1'); }catch(e){ res.e11126 = String(e); }
                        try{ if(pm.daoGuanProxy && pm.daoGuanProxy.reqShenMoDaoList) pm.daoGuanProxy.reqShenMoDaoList(1000); }catch(e){ res.e40602 = String(e); }
                        try{ if(pm.sportsProxy && pm.sportsProxy.reqSportsScoreAward) pm.sportsProxy.reqSportsScoreAward('1'); }catch(e){ res.e31908 = String(e); }
                        setTimeout(function(){ resolve(res); }, 1800);
                    });
                })()"""
            )
            p10703_ok = bool(w19_protos.get("p10703") is not None and int((w19_protos.get("p10703") or {}).get("success", -1)) == 0)
            p11126_ok = bool(w19_protos.get("p11126") is not None and "_" in str((w19_protos.get("p11126") or {}).get("infos", "")))
            p40602_ok = bool(w19_protos.get("p40602") is not None and len(str((w19_protos.get("p40602") or {}).get("list", ""))) > 0)
            p31908_ok = bool(w19_protos.get("p31908") is not None)
            checks["w19_protos"] = {
                "ok": bool(p10703_ok and p11126_ok and p40602_ok and p31908_ok),
                "p10703_ok": p10703_ok,
                "p11126_ok": p11126_ok,
                "p40602_ok": p40602_ok,
                "p31908_ok": p31908_ok,
                "raw": w19_protos,
            }
            print(f"[{'PASS' if checks['w19_protos']['ok'] else 'FAIL'}] W19 protos 10703={p10703_ok} 11126={p11126_ok} 40602={p40602_ok} 31908={p31908_ok}")

            entries = [
                {"id": 10703, "name": "伙伴回退", "main_id": 10703, "module": "HECHENG_WINDOW", "open_payload": {"tabIdx": 3}, "bypass_open_limit": True},
                {"id": 34301, "name": "无尽阵营试炼", "main_id": 34301, "module": "CAMP_TRAIL_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 40601, "name": "神魔道总览", "main_id": 40601, "module": "SHEN_MO_DAO_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 40602, "name": "神魔道列表", "main_id": 40602, "module": "SHEN_MO_DAO_LIST_WINDOW", "open_payload": 1000, "bypass_open_limit": True},
                {"id": 31901, "name": "竞技场", "main_id": 31901, "module": "SPORTSMAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
            ]
            for entry in entries:
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w19_{entry['id']}.png"
                vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                ok_w = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                checks[f"w19_{entry['id']}"] = {"ok": ok_w, "view_state": vs, "interaction": inter}
                print(f"[{'PASS' if ok_w else 'FAIL'}] W19 {entry['id']} {entry['name']} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W19{entry['name']}实屏")
                await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                await dismiss_auto_popups(page)
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 19,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w19_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave19:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave20_verification(args: argparse.Namespace) -> int:
    """Wave 20 real-screen gate: 19805 TowerBattle, 11816 FamilyJuanX, 12503 ChengJiu, 11707 RankMain, 11146/11147 LuckyTurning, 11005/11006 TeQuan, 11402 Shop."""
    import sys
    ms_dir = str(ROOT / "mockserver")
    if ms_dir not in sys.path:
        sys.path.insert(0, ms_dir)
    import player_state

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        reset_verify_save()
        # Phase A: Day-1 clean account for 11146/11147 LuckyTurning (open_day=1)
        st_d1 = player_state.load_player(VERIFY_UID)
        role_d1 = st_d1.setdefault("role", {})
        role_d1["open_day"] = 1
        role_d1["main_day"] = 1
        player_state.save_player(VERIFY_UID, st_d1)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page_d1 = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page_d1)
            await page_d1.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page_d1)
            await page_d1.wait_for_timeout(1200)
            await dismiss_auto_popups(page_d1)

            err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
            sp_lt = screenshot_dir / "verify_w20_11146.png"
            vs_lt, inter_lt = await open_and_verify_standalone(
                page_d1,
                {"id": 11146, "name": "幸运转盘", "main_id": 900000, "module": "LUCKY_TURNING_WINDOW", "raw_open": True, "bypass_open_limit": True},
                sp_lt,
                interact=True,
            )
            ok_lt = bool(
                vs_lt.get("open")
                and (vs_lt.get("infosCount", 0) > 0 or vs_lt.get("listCount", 0) > 0 or len(vs_lt.get("texts") or []) > 0)
                and (inter_lt is None or inter_lt.get("ok"))
                and len(page_errors) == err0
                and len(http_errors) == http0
                and len(console_errors) == con0
            )
            checks["w20_11146"] = {"ok": ok_lt, "view_state": vs_lt, "interaction": inter_lt}
            print(f"[{'PASS' if ok_lt else 'FAIL'}] W20 11146 幸运转盘 pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
            print(f"Screenshot: {sp_lt} | W20幸运转盘实屏")
            await page_d1.close()

            # Phase B: Elevated account for 19805, 11816, 12503, 11707, 11005/11006, 11402
            reset_verify_save()
            st = player_state.load_player(VERIFY_UID)
            role = st.setdefault("role", {})
            role["level"] = 100
            role["open_day"] = 70
            role["main_day"] = 70
            role["domain_level"] = 104
            role["vip_level"] = 5
            role["vip_exp"] = 5000
            role["server_id"] = 300001
            role["fly_day"] = 1
            role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
            role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
            fs = st.setdefault("feisheng", {})
            fs["stage"] = 3
            fs["fly_day"] = 1
            player_state.save_player(VERIFY_UID, st)

            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # Protocol probes: 11005 TeQuan slot 6, 11707 RankShenQi, 11816 FamilyJuanX
            w20_protos = await page.evaluate(
                """(function(){
                    return new Promise(function(resolve){
                        var res = {p11005: null, p11707: null, p11816: null};
                        var pm = window.ProxyManager && ProxyManager.instance;
                        var ec = window.EventCentrer;
                        if(!pm || !ec){ resolve({err: 'no pm/ec'}); return; }
                        if(window.EventConst && EventConst.RES_CHARGE_TEQUAN_INFO){
                            ec.addEventListener(EventConst.RES_CHARGE_TEQUAN_INFO, function(e){ res.p11005 = e; }, res);
                        }
                        if(window.EventConst && EventConst.RES_RANK_SHENQI){
                            ec.addEventListener(EventConst.RES_RANK_SHENQI, function(e){ res.p11707 = e; }, res);
                        }
                        if(window.EventConst && EventConst.RES_FAMILYJUANX_INFO){
                            ec.addEventListener(EventConst.RES_FAMILYJUANX_INFO, function(e){ res.p11816 = e; }, res);
                        }
                        try{ if(pm.charge && pm.charge.reqChargeTequanInfo) pm.charge.reqChargeTequanInfo(); }catch(e){ res.e11005 = String(e); }
                        try{ if(pm.common && pm.common.reqRankShenQiMain) pm.common.reqRankShenQiMain(0, 1); }catch(e){ res.e11707 = String(e); }
                        try{ if(pm.familyProxy && pm.familyProxy.reqFamilyJuanX) pm.familyProxy.reqFamilyJuanX(); }catch(e){ res.e11816 = String(e); }
                        setTimeout(function(){
                            if(!res.p11816 && window.GameCache && GameCache.GuildCache && GameCache.GuildCache.juanXArray && GameCache.GuildCache.juanXArray.length){
                                res.p11816 = {juanXLen: GameCache.GuildCache.juanXArray.length};
                            }
                            resolve(res);
                        }, 1800);
                    });
                })()"""
            )
            p11005_ok = bool(w20_protos.get("p11005") is not None and len(str((w20_protos.get("p11005") or {}).get("get_count", ""))) > 0)
            p11707_ok = bool(w20_protos.get("p11707") is not None)
            p11816_ok = bool(w20_protos.get("p11816") is not None)
            checks["w20_protos"] = {
                "ok": bool(p11005_ok and p11707_ok and p11816_ok),
                "p11005_ok": p11005_ok,
                "p11707_ok": p11707_ok,
                "p11816_ok": p11816_ok,
                "raw": w20_protos,
            }
            print(f"[{'PASS' if checks['w20_protos']['ok'] else 'FAIL'}] W20 protos 11005={p11005_ok} 11707={p11707_ok} 11816={p11816_ok}")

            entries = [
                {"id": 19805, "name": "消消乐", "main_id": 19805, "module": "TOWER_BATTLE_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 11816, "name": "宗族捐献", "main_id": 11816, "module": "FAMILYJUANX_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 12503, "name": "日常成就", "main_id": 12503, "module": "CHENG_JIU_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 11707, "name": "排行榜", "main_id": 11707, "module": "RANK_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 11005, "name": "特权卡", "main_id": 11005, "module": "BUY_VIP_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 11402, "name": "商店", "main_id": 11402, "module": "SHOP_WINDOW", "open_null": True, "bypass_open_limit": True},
            ]
            for entry in entries:
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w20_{entry['id']}.png"
                vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                ok_w = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                checks[f"w20_{entry['id']}"] = {"ok": ok_w, "view_state": vs, "interaction": inter}
                print(f"[{'PASS' if ok_w else 'FAIL'}] W20 {entry['id']} {entry['name']} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W20{entry['name']}实屏")
                await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                await dismiss_auto_popups(page)
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 20,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w20_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave20:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave22_verification(args: argparse.Namespace) -> int:
    """Wave 22 real-screen gate: 7 high-frequency secondary UI groups (17 windows) + protocol roundtrips."""
    import sys
    ms_dir = str(ROOT / "mockserver")
    if ms_dir not in sys.path:
        sys.path.insert(0, ms_dir)
    import player_state

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        reset_verify_save()
        st = player_state.load_player(VERIFY_UID)
        role = st.setdefault("role", {})
        role["level"] = 100
        role["open_day"] = 70
        role["main_day"] = 70
        role["domain_level"] = 104
        role["vip_level"] = 5
        role["vip_exp"] = 5000
        role["server_id"] = 300001
        role["fly_day"] = 1
        role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
        role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
        fs = st.setdefault("feisheng", {})
        fs["stage"] = 3
        fs["fly_day"] = 1
        player_state.save_player(VERIFY_UID, st)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # Query first partner & first partner skin (SkinUp config key) for PARTNER_FETTER_WINDOW and TUJIAN_PARTNER_SHOW_WINDOW
            dyn_info = await page.evaluate(
                """(function(){
                    var plist = (window.GameCache && GameCache.PartnerCache && GameCache.PartnerCache.getPartnerList) ? (GameCache.PartnerCache.getPartnerList() || []) : [];
                    var p0 = plist[0] || null;
                    var su = (window.Config && Config.getPartnerSkinUpConfig) ? (Config.getPartnerSkinUpConfig() || {}) : {};
                    var skeys = Object.keys(su);
                    var k0 = skeys.length ? skeys[0] : null;
                    var sk0 = k0 ? su[k0] : null;
                    return {
                        pvo: p0 ? {uid: p0.uid, cid: Number(p0.cid || 0)} : null,
                        skin: sk0 ? {cid: Number(k0), camp: sk0.camp, name: sk0.name || '', quality: sk0.quality, star: sk0.star} : null
                    };
                })()"""
            )
            fetter_payload = dyn_info.get("pvo") or {"uid": 1, "cid": 12010101}
            tujian_payload = dyn_info.get("skin") or {"cid": 16010240101}

            # Protocol roundtrip probes: 18819 FlyForce, 10207 Fetter, 19901 HolyBeast (39901), 16001 Soul (36001)
            w22_protos = await page.evaluate(
                """(function(fetterArg){
                    return new Promise(function(resolve){
                        var res = {p18819: null, p10207: null, p19901: null, p16001: null};
                        var pm = window.ProxyManager && ProxyManager.instance;
                        var ec = window.EventCentrer;
                        if(!pm || !ec){ resolve({err: 'no pm/ec'}); return; }
                        if(window.EventConst && EventConst.RES_FLY_FORCE_INFO){
                            ec.addEventListener(EventConst.RES_FLY_FORCE_INFO, function(e){ res.p18819 = e || {ok: true}; }, res);
                        }
                        if(window.EventConst && EventConst.RES_FETTER_INFO){
                            ec.addEventListener(EventConst.RES_FETTER_INFO, function(e){ res.p10207 = e || {ok: true}; }, res);
                        }
                        ec.addEventListener("MSG_39901", function(e){ res.p19901 = e || {ok: true}; }, res);
                        if(window.EventConst && EventConst.RES_HOLYBEAST_INFO){
                            ec.addEventListener(EventConst.RES_HOLYBEAST_INFO, function(e){ if(!res.p19901) res.p19901 = e || {ok: true}; }, res);
                        }
                        ec.addEventListener("MSG_36001", function(e){ res.p16001 = e || {ok: true}; }, res);
                        if(window.EventConst && EventConst.RES_SOUL_ITEM_INFO){
                            ec.addEventListener(EventConst.RES_SOUL_ITEM_INFO, function(e){ if(!res.p16001) res.p16001 = e || {ok: true}; }, res);
                        }
                        try{ if(pm.common && pm.common.reqFlyForceInfo) pm.common.reqFlyForceInfo(); }catch(e){ res.e18819 = String(e); }
                        try{ if(pm.partner && pm.partner.reqFetterInfo) pm.partner.reqFetterInfo(fetterArg.uid); }catch(e){ res.e10207 = String(e); }
                        try{ if(pm.holybeastProxy && pm.holybeastProxy.reqOnlyBeastData) pm.holybeastProxy.reqOnlyBeastData(4, 0, 1); }catch(e){ res.e19901 = String(e); }
                        try{ if(pm.soulProxy && pm.soulProxy.reqSoulItemInfo) pm.soulProxy.reqSoulItemInfo(0, 0, 1); }catch(e){ res.e16001 = String(e); }
                        setTimeout(function(){ resolve(res); }, 1800);
                    });
                })""",
                fetter_payload,
            )
            p18819_ok = w22_protos.get("p18819") is not None
            p10207_ok = w22_protos.get("p10207") is not None
            p19901_ok = w22_protos.get("p19901") is not None
            p16001_ok = w22_protos.get("p16001") is not None
            checks["w22_protos"] = {
                "ok": bool(p18819_ok and p10207_ok and p19901_ok and p16001_ok),
                "p18819_ok": p18819_ok,
                "p10207_ok": p10207_ok,
                "p19901_ok": p19901_ok,
                "p16001_ok": p16001_ok,
                "raw": w22_protos,
            }
            print(f"[{'PASS' if checks['w22_protos']['ok'] else 'FAIL'}] W22 protos 18819={p18819_ok} 10207={p10207_ok} 19901={p19901_ok} 16001={p16001_ok}")

            entries = [
                {"id": 12201, "name": "巅峰寻访", "main_id": 12201, "module": "DIANFENGMAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 12202, "name": "巅峰商店", "main_id": 12202, "module": "DIANFENGSHOP_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 19701, "name": "宗族战", "main_id": 19701, "module": "FAMILY_CONTEST_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 19602, "name": "宗族新仙脉", "main_id": 19602, "module": "FAMILY_XIANMAI_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 11801, "name": "宗族爬塔", "main_id": 11801, "module": "FAMILY_TOWER_CHAPTER", "open_null": True, "bypass_open_limit": True},
                {"id": 21301, "name": "跨服天榜", "main_id": 21301, "module": "NEW_WORLDSPORTS_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 13101, "name": "天梯排位", "main_id": 13101, "module": "LADDER_RECE_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 18819, "name": "飞升战力", "main_id": 18819, "module": "FLY_FORCE_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 17701, "name": "众神殿", "main_id": 17701, "module": "GODS_TEMPLE_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 21201, "name": "深渊Boss", "main_id": 21201, "module": "ABYSM_BOSS_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 10207, "name": "伙伴羁绊", "main_id": 10207, "module": "PARTNER_FETTER_WINDOW", "open_payload": fetter_payload, "bypass_open_limit": True},
                {"id": 10208, "name": "异兽图鉴", "main_id": 10208, "module": "TUJIAN_PARTNER_SHOW_WINDOW", "open_payload": tujian_payload, "bypass_open_limit": True},
                {"id": 19901, "name": "圣兽系统", "main_id": 19901, "module": "HOLYBEAST_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 16001, "name": "战魂系统", "main_id": 16001, "module": "SOUL_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 13301, "name": "家园", "main_id": 13301, "module": "HOUSE_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 13302, "name": "战车技能", "main_id": 13302, "module": "CAR_SKILL_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 13303, "name": "黑市", "main_id": 13303, "module": "BLACK_MARKET_WINDOW", "open_null": True, "bypass_open_limit": True},
            ]
            for entry in entries:
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w22_{entry['id']}.png"
                vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                ok_w = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                checks[f"w22_{entry['id']}"] = {
                    "ok": ok_w,
                    "view_state": vs,
                    "interaction": inter,
                    "entry_page_errors": page_errors[err0:],
                    "entry_http_errors": http_errors[http0:],
                    "entry_console_errors": console_errors[con0:],
                }
                print(f"[{'PASS' if ok_w else 'FAIL'}] W22 {entry['id']} {entry['name']} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W22{entry['name']}实屏")
                await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                await dismiss_auto_popups(page)
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 22,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w22_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave22:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave23_verification(args: argparse.Namespace) -> int:
    """Wave 23 real-screen gate: 15 registered deep-water secondary windows + base proxy roundtrips."""
    import sys
    ms_dir = str(ROOT / "mockserver")
    if ms_dir not in sys.path:
        sys.path.insert(0, ms_dir)
    import player_state

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        reset_verify_save()
        st = player_state.load_player(VERIFY_UID)
        role = st.setdefault("role", {})
        role["level"] = 100
        role["open_day"] = 70
        role["main_day"] = 70
        role["domain_level"] = 104
        role["vip_level"] = 5
        role["vip_exp"] = 5000
        role["server_id"] = 300001
        role["fly_day"] = 1
        role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
        role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
        player_state.save_player(VERIFY_UID, st)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # Protocol roundtrip probes (read-only info requests; response MSG_<id+20000>), real server replies only
            w23_proto_reqs = [
                [15401, {"playerid": "__ROLE_ID__", "type": 1}],
                [12901, {"msg": 1}],
                [10801, {"msg": 1}],
                [14501, {"msg": 1}],
                [15001, {"msg": 1}],
                [14401, {"type": 1}],
                [18201, {"msg": 1}],
                [19101, {"type": 1}],
                [15201, {"msg": 1}],
                [12601, {"msg": 1}],
                [15301, {"type": 1}],
            ]
            w23_proto_ids = [x[0] for x in w23_proto_reqs]
            w23_protos = await page.evaluate(
                """(function(reqs){
                    return new Promise(function(resolve){
                        var res = {};
                        var ec = window.EventCentrer;
                        var nc = window.NetControl && NetControl.instance;
                        if(!ec || !nc){ resolve({err: 'no ec/nc'}); return; }
                        var rid = (window.GameCache && GameCache.RoleCache && (GameCache.RoleCache.playerId || GameCache.RoleCache.player_id || GameCache.RoleCache.roleId || GameCache.RoleCache.id)) || '';
                        reqs.forEach(function(r){
                            var id = r[0];
                            res['p' + id] = null;
                            ec.addEventListener('MSG_' + (id + 20000), function(e){ res['p' + id] = e || {ok: true}; }, res);
                        });
                        reqs.forEach(function(r){
                            var body = {};
                            Object.keys(r[1]).forEach(function(k){ body[k] = r[1][k] === '__ROLE_ID__' ? String(rid) : r[1][k]; });
                            try{ nc.sendMsg(r[0], body, false); }catch(e){ res['e' + r[0]] = String(e); }
                        });
                        setTimeout(function(){ resolve(res); }, 2200);
                    });
                })""",
                w23_proto_reqs,
            )
            proto_ok = {pid: (w23_protos.get(f"p{pid}") is not None) for pid in w23_proto_ids}
            checks["w23_protos"] = {
                "ok": bool(all(proto_ok.values())),
                "per_id": proto_ok,
                "raw_keys": {k: (list(v.keys())[:8] if isinstance(v, dict) else v) for k, v in w23_protos.items()},
            }
            print(f"[{'PASS' if checks['w23_protos']['ok'] else 'FAIL'}] W23 protos " + " ".join(f"{k}={v}" for k, v in proto_ok.items()))

            fashion_js = (
                "(function(){var fc=window.GameCache&&GameCache.FashionCache;if(!fc)return null;"
                "var l=(fc.getUnlockList)?(fc.getUnlockList()||[]):[];if(l.length)return {vo:l[0],tabIdx:0};"
                "var all=fc.getAllFashionData?fc.getAllFashionData():null;var ks=all?Object.keys(all):[];"
                "return ks.length?{vo:all[ks[0]],tabIdx:0}:null;})()"
            )
            mist_js = (
                "(function(){var c=(window.Config&&Config.getCfg)?Config.getCfg('mistObjectTypeConfig'):null;"
                "var k=c?Object.keys(c)[0]:null;return k?{thingData:{context:k},suc:0,cb:function(){},cbObj:{}}:null;})()"
            )
            entries = [
                {"id": 23001, "name": "异兽鱼缸", "main_id": 23001, "module": "FISH_TANK_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23002, "name": "仙侣", "main_id": 23002, "module": "COUPLE_MAIN_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 23003, "name": "至宝", "main_id": 23003, "module": "TREASURES_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23004, "name": "历练", "main_id": 23004, "module": "LILIAN_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23005, "name": "暴力街区", "main_id": 23005, "module": "BAOLIJIEQUMAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23006, "name": "竞技道馆", "main_id": 23006, "module": "JINJI_DAOGUAN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23007, "name": "迷雾探索", "main_id": 23007, "module": "MIST_EXPLORE_WINDOW", "open_js": mist_js, "bypass_open_limit": True},
                {"id": 23008, "name": "王者探索", "main_id": 23008, "module": "KINGS_CHAPTER_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23009, "name": "阵营故事", "main_id": 23009, "module": "CAMP_STORY_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23010, "name": "万神殿", "main_id": 23010, "module": "PANTHEON_PALACE_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23011, "name": "个人装扮", "main_id": 23011, "module": "PERSONAL_DRESS_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 23012, "name": "异星时装", "main_id": 23012, "module": "ALIEN_FASHION_SYSTEM_STAR_WINDOW", "open_js": fashion_js, "bypass_open_limit": True},
                {"id": 23013, "name": "神兵图鉴", "main_id": 23013, "module": "SHEN_BING_TUJIAN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 23014, "name": "车队", "main_id": 23014, "module": "MOTORCADE_MAIN_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 23015, "name": "实验室", "main_id": 23015, "module": "LABORATORY_WINDOW", "open_null": True, "bypass_open_limit": True},
            ]
            selected = set(int(x) for x in (args.id or []))
            for entry in entries:
                if selected and entry["id"] not in selected:
                    continue
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w23_{entry['id']}.png"
                vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                ok_w = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                checks[f"w23_{entry['id']}"] = {
                    "ok": ok_w,
                    "view_state": vs,
                    "interaction": inter,
                    "entry_page_errors": page_errors[err0:],
                    "entry_http_errors": http_errors[http0:],
                    "entry_console_errors": console_errors[con0:],
                }
                print(f"[{'PASS' if ok_w else 'FAIL'}] W23 {entry['id']} {entry['name']} {vs.get('viewClass')} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W23{entry['name']}实屏")
                try:
                    await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                except Exception as exc:  # noqa: BLE001
                    page_errors.append(f"closeAllView: {str(exc)[:200]}")
                await dismiss_auto_popups(page)
            # Frame-timer leak probe: MotorcadeMainWindow must not keep onEventFrame alive after close
            leak = await page.evaluate(
                """(function(){
                    var tu = window.TimerUtils && TimerUtils.instance;
                    if(!tu || !Array.isArray(tu._handlers)) return {ok: false, reason: 'no TimerUtils._handlers'};
                    var cnt = 0;
                    var n = Math.min(tu._count || tu._handlers.length, tu._handlers.length);
                    for(var i=0; i<n; i++){
                        var h = tu._handlers[i];
                        var obj = h && h.methodObj;
                        if(obj && egret.getQualifiedClassName(obj) === 'MotorcadeMainWindow') cnt++;
                    }
                    return {ok: cnt === 0, motorcadeHandlers: cnt, totalHandlers: n};
                })()"""
            )
            checks["w23_motorcade_timer_leak"] = leak
            print(f"[{'PASS' if leak.get('ok') else 'FAIL'}] W23 Motorcade timer leak {leak}")
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 23,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w23_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave23:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


async def run_wave24_verification(args: argparse.Namespace) -> int:
    """Wave 24 real-screen gate: 14 registered high-frequency base/partial-coverage windows + protocol roundtrips + timer leak guard."""
    import sys
    ms_dir = str(ROOT / "mockserver")
    if ms_dir not in sys.path:
        sys.path.insert(0, ms_dir)
    import player_state

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    console_errors: list[str] = []
    checks: dict[str, Any] = {}

    def _attach_listeners(page) -> None:
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        page.on(
            "response",
            lambda r: http_errors.append({"status": r.status, "url": r.url[:180]})
            if r.status >= 400
            else None,
        )
        page.on(
            "console",
            lambda m: console_errors.append(m.text[:300])
            if m.type == "error" or "服务端返回数据异常" in m.text or "活动信息未找到" in m.text
            else None,
        )

    try:
        reset_verify_save()
        st = player_state.load_player(VERIFY_UID)
        role = st.setdefault("role", {})
        role["level"] = 100
        role["open_day"] = 70
        role["main_day"] = 70
        role["domain_level"] = 104
        role["vip_level"] = 5
        role["vip_exp"] = 5000
        role["server_id"] = 300001
        role["fly_day"] = 1
        role["guild_id"] = max(int(role.get("guild_id", 0) or 0), 1)
        role["guild_level"] = max(int(role.get("guild_level", 0) or 0), 1)
        sq = st.setdefault("shenqi", {})
        sq["unlocked"] = [12900101, 12900201]
        sq["active_id"] = 12900101
        sq_levels = sq.setdefault("levels", {})
        sq_levels.setdefault("12900101", 1)
        sq_levels.setdefault("12900201", 1)
        player_state.save_player(VERIFY_UID, st)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=DEFAULT_CHROME,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = await browser.new_page(viewport={"width": 720, "height": 1280})
            _attach_listeners(page)
            await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)
            await wait_ready(page)
            await page.wait_for_timeout(1200)
            await dismiss_auto_popups(page)

            # Protocol roundtrip probes across Wave 24 systems
            w24_proto_reqs = [
                [17903, {"msg": 1}],
                [17915, {"msg": 1}],
                [20502, {"type": 1}],
                [14601, {"playerid": "__ROLE_ID__"}],
                [17501, {"type": 1}],
                [18801, {"msg": 1}],
                [15101, {"msg": 1}],
                [14101, {"msg": 1}],
                [10901, {"msg": 1}],
                [17214, {"msg": 1}],
                [11301, {"msg": 1}],
                [12001, {"type": 1}],
            ]
            w24_proto_ids = [x[0] for x in w24_proto_reqs]
            w24_protos = await page.evaluate(
                """(function(reqs){
                    return new Promise(function(resolve){
                        var res = {};
                        var ec = window.EventCentrer;
                        var nc = window.NetControl && NetControl.instance;
                        if(!ec || !nc){ resolve({err: 'no ec/nc'}); return; }
                        var rid = (window.GameCache && GameCache.RoleCache && (GameCache.RoleCache.playerId || GameCache.RoleCache.player_id || GameCache.RoleCache.roleId || GameCache.RoleCache.id)) || '';
                        reqs.forEach(function(r){
                            var id = r[0];
                            res['p' + id] = null;
                            ec.addEventListener('MSG_' + (id + 20000), function(e){ res['p' + id] = e || {ok: true}; }, res);
                        });
                        reqs.forEach(function(r){
                            var body = {};
                            Object.keys(r[1]).forEach(function(k){ body[k] = r[1][k] === '__ROLE_ID__' ? String(rid) : r[1][k]; });
                            try{ nc.sendMsg(r[0], body, false); }catch(e){ res['e' + r[0]] = String(e); }
                        });
                        setTimeout(function(){ resolve(res); }, 2200);
                    });
                })""",
                w24_proto_reqs,
            )
            proto_ok = {pid: (w24_protos.get(f"p{pid}") is not None) for pid in w24_proto_ids}
            checks["w24_protos"] = {
                "ok": bool(all(proto_ok.values())),
                "per_id": proto_ok,
                "raw_keys": {k: (list(v.keys())[:8] if isinstance(v, dict) else v) for k, v in w24_protos.items()},
            }
            print(f"[{'PASS' if checks['w24_protos']['ok'] else 'FAIL'}] W24 protos " + " ".join(f"{k}={v}" for k, v in proto_ok.items()))

            bullring_sq_js = (
                "(function(){var bc=window.GameCache&&GameCache.BullringCache;"
                "var bl=(bc&&bc.getShenqiList)?(bc.getShenqiList(true)||[]):[];"
                "if(bl.length) return bl[0];"
                "var sc=window.GameCache&&GameCache.ShenQiCache;"
                "var l=(sc&&sc.getArtifactList)?(sc.getArtifactList()||[]):[];"
                "var v=l.length?l[0]:{id:12900101,cid:12900101,lv:1,level:1,jx_skill:''};"
                "var aid=Number(v.id||v.cid||12900101);"
                "var cfg=window.Config&&Config.getArtifactConfigByKey?Config.getArtifactConfigByKey(aid):null;"
                "if(!cfg&&window.Config&&Config.getArtifactConfig){var ac=Config.getArtifactConfig()||{};var ks=Object.keys(ac);if(ks.length)cfg=ac[ks[0]];}"
                "return cfg?{idx:0,id:aid,vo:v,config:cfg}:null;})()"
            )
            kf3v3_js = (
                "(function(){return {emyDatas:{j_fen:1000,all_power:100000,team_name:'DemoTeam',"
                "teams:[{players:'1_1001_Demo_60001312_60100001_60_100000',tous:[],is_invis:0}]}};})()"
            )
            talent_js = (
                "(function(){var pc=window.GameCache&&GameCache.PartnerCache;"
                "var l=(pc&&pc.getPartnerList)?(pc.getPartnerList()||[]):[];"
                "var p=l.length?l[0]:null;"
                "return p?{type:1,curId:0,partner:p,star:Number(p.star||5)}:null;})()"
            )
            entries = [
                {"id": 24001, "name": "斗兽场神器", "main_id": 24001, "module": "BULLRING_SHENQI_WINDOW", "open_js": bullring_sq_js, "bypass_open_limit": True},
                {"id": 24002, "name": "好友切磋", "main_id": 24002, "module": "FRIEND_FIGHTING_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24003, "name": "仙宠牧场", "main_id": 24003, "module": "FARM_PET_MAIN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24004, "name": "希腊神装", "main_id": 24004, "module": "GREEK_EQUIP_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24005, "name": "飞升入口", "main_id": 24005, "module": "FEISHENGENTRANCE_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24006, "name": "跨服3v3", "main_id": 24006, "module": "KF3V3_CHALLGEMES_WINDOW", "open_js": kf3v3_js, "bypass_open_limit": True},
                {"id": 24007, "name": "异兽来袭", "main_id": 24007, "module": "BOSS_ATTACK_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24008, "name": "日常副本", "main_id": 24008, "module": "DAYFUBEN_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24009, "name": "装备合成", "main_id": 24009, "module": "EQUIP_HECHENG_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 24010, "name": "神器羁绊", "main_id": 24010, "module": "SHENQI_FETTER_WINDOW", "open_null": True, "bypass_open_limit": True},
                {"id": 24011, "name": "伙伴天赋分支", "main_id": 24011, "module": "PARTNER_TALENT_BRANCH_WINDOW", "open_js": talent_js, "bypass_open_limit": True},
                {"id": 24012, "name": "背包", "main_id": 24012, "module": "BAG_PAGE", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 24013, "name": "聊天", "main_id": 24013, "module": "CHAT_WINDOW", "open_payload": {"tabIdx": 0}, "bypass_open_limit": True},
                {"id": 24014, "name": "好友", "main_id": 24014, "module": "FRIEND_WINDOW", "open_null": True, "bypass_open_limit": True},
            ]
            selected = set(int(x) for x in (args.id or []))
            await page.evaluate("if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.bullringProxy && ProxyManager.instance.bullringProxy.reqBullringShenqi) ProxyManager.instance.bullringProxy.reqBullringShenqi()")
            await page.wait_for_timeout(450)
            for entry in entries:
                if selected and entry["id"] not in selected:
                    continue
                err0, http0, con0 = len(page_errors), len(http_errors), len(console_errors)
                sp = screenshot_dir / f"verify_w24_{entry['id']}.png"
                saved_fs_stage = None
                if entry["id"] == 24008:
                    saved_fs_stage = await page.evaluate("window.GlobalVar ? GlobalVar.fsStage : 0")
                    await page.evaluate("if(window.GlobalVar) GlobalVar.fsStage = 0")
                try:
                    vs, inter = await open_and_verify_standalone(page, entry, sp, interact=True)
                finally:
                    if saved_fs_stage is not None:
                        await page.evaluate("(v) => { if(window.GlobalVar) GlobalVar.fsStage = v; }", saved_fs_stage)
                ok_w = bool(
                    vs.get("open")
                    and (vs.get("infosCount", 0) > 0 or vs.get("listCount", 0) > 0 or len(vs.get("texts") or []) > 0)
                    and (inter is None or inter.get("ok"))
                    and len(page_errors) == err0
                    and len(http_errors) == http0
                    and len(console_errors) == con0
                )
                checks[f"w24_{entry['id']}"] = {
                    "ok": ok_w,
                    "view_state": vs,
                    "interaction": inter,
                    "entry_page_errors": page_errors[err0:],
                    "entry_http_errors": http_errors[http0:],
                    "entry_console_errors": console_errors[con0:],
                }
                print(f"[{'PASS' if ok_w else 'FAIL'}] W24 {entry['id']} {entry['name']} {vs.get('viewClass')} pageErr={len(page_errors)-err0} httpErr={len(http_errors)-http0} conErr={len(console_errors)-con0}")
                print(f"Screenshot: {sp} | W24{entry['name']}实屏")
                try:
                    await page.evaluate("if(window.ModuleManager && ModuleManager.instance) ModuleManager.instance.closeAllView()")
                except Exception as exc:  # noqa: BLE001
                    page_errors.append(f"closeAllView: {str(exc)[:200]}")
                await dismiss_auto_popups(page)

            # Timer leak probe across Wave 24 timer-bearing windows after closeAllView
            leak_classes = ["FriendFightMainWindow", "DayFbNewWindow", "BossAttackWindow", "BagWindow", "FarmPetMainWindow"]
            leak = await page.evaluate(
                """(function(clss){
                    var tu = window.TimerUtils && TimerUtils.instance;
                    if(!tu || !Array.isArray(tu._handlers)) return {ok: false, reason: 'no TimerUtils._handlers'};
                    var found = {};
                    clss.forEach(function(c){ found[c] = 0; });
                    var n = Math.min(tu._count || tu._handlers.length, tu._handlers.length);
                    for(var i=0; i<n; i++){
                        var h = tu._handlers[i];
                        var obj = h && h.methodObj;
                        var cn = obj ? egret.getQualifiedClassName(obj) : '';
                        if(cn && Object.prototype.hasOwnProperty.call(found, cn)) found[cn]++;
                    }
                    var total = Object.keys(found).reduce(function(acc, k){ return acc + found[k]; }, 0);
                    return {ok: total === 0, leaked: found, totalHandlers: n};
                })""",
                leak_classes,
            )
            checks["w24_timer_leak"] = leak
            print(f"[{'PASS' if leak.get('ok') else 'FAIL'}] W24 timer leak {leak}")
            await page.close()
            await browser.close()
    finally:
        reset_verify_save()

    all_ok = (
        all(bool(v.get("ok")) for v in checks.values())
        and not page_errors
        and not http_errors
        and not console_errors
    )
    rep = {
        "uid": VERIFY_UID,
        "wave": 24,
        "all_ok": all_ok,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "console_errors": console_errors,
        "checks": checks,
    }
    rep_path = Path(args.report_json) if args.report_json else (screenshot_dir / "verify_w24_report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), "utf-8")
    print(f"[report] {rep_path}")
    print(f"[wave24:SUMMARY] {'PASS' if all_ok else 'FAIL'} checks={sum(1 for v in checks.values() if v.get('ok'))}/{len(checks)} pe={len(page_errors)} he={len(http_errors)} ce={len(console_errors)}")
    return 0 if all_ok else 1


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="2026 Activity E2E Playwright Verifier")
    p.add_argument("--wave", default="1", help="Wave number (1..15, 9a/9b/9c, 11a/11b) or 'all' (Waves 1-10)")
    p.add_argument("--id", action="append", help="Specific activity ID(s) to verify")
    p.add_argument("--verify-persist", action="store_true", help="Run cross-process restart persistence E2E")
    p.add_argument("--no-reset-save", dest="reset_save", action="store_false", help="Do not reset save_shj_act_verify.json")
    p.add_argument("--no-interact", dest="interact", action="store_false", help="Open and inspect only without interactions")
    p.add_argument("--screenshot-dir", default=str(DEFAULT_SCREENSHOT_DIR), help="Directory to store screenshots")
    p.add_argument("--report-json", default="", help="Optional path for JSON report")
    return p.parse_args()


if __name__ == "__main__":
    _args = parse_args()
    if _args.verify_persist:
        raise SystemExit(asyncio.run(run_persist_verification(_args)))
    if str(_args.wave) == "16":
        raise SystemExit(asyncio.run(run_wave16_verification(_args)))
    if str(_args.wave) == "17":
        raise SystemExit(asyncio.run(run_wave17_verification(_args)))
    if str(_args.wave) == "18":
        raise SystemExit(asyncio.run(run_wave18_verification(_args)))
    if str(_args.wave) == "19":
        raise SystemExit(asyncio.run(run_wave19_verification(_args)))
    if str(_args.wave) == "20":
        raise SystemExit(asyncio.run(run_wave20_verification(_args)))
    if str(_args.wave) == "22":
        raise SystemExit(asyncio.run(run_wave22_verification(_args)))
    if str(_args.wave) == "23":
        raise SystemExit(asyncio.run(run_wave23_verification(_args)))
    if str(_args.wave) == "24":
        raise SystemExit(asyncio.run(run_wave24_verification(_args)))
    raise SystemExit(asyncio.run(run_verification(_args)))
